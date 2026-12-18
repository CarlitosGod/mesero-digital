import { ChangeDetectorRef, Component, DestroyRef, ElementRef, OnInit, computed, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { switchMap, tap, timer } from 'rxjs';

import { EstadoPedido, MotivoCancelacion, Pedido, PlatoCocina } from '../../core/models';
import { StaffNav } from '../../core/staff-nav';
import { StaffService } from '../../core/staff.service';
import { conTransicion } from '../../core/movimiento';

interface Columna {
  estado: EstadoPedido;
  titulo: string;
  boton: string;
}

// Opciones que ve la cocina al cancelar. El cliente recibe un texto propio que arma el backend.
const MOTIVOS: { valor: MotivoCancelacion; texto: string }[] = [
  { valor: 'sin_ingredientes', texto: 'Faltan ingredientes' },
  { valor: 'cocina_saturada', texto: 'Cocina saturada' },
  { valor: 'duplicado', texto: 'Pedido duplicado' },
  { valor: 'solicitud_cliente', texto: 'Lo pidió el cliente' },
  { valor: 'otro', texto: 'Otro motivo' },
];

// A partir de estos minutos la comanda se marca como demorada
const MINUTOS_ALERTA = 15;

// Preferencia del sonido de comanda nueva, guardada en este navegador
const CLAVE_SONIDO = 'cocina-sonido';

/** Tablero de la cocina: los pedidos pasan de columna en columna. */
@Component({
  selector: 'app-cocina',
  imports: [StaffNav],
  templateUrl: './cocina.html',
})
export class Cocina implements OnInit {
  private api = inject(StaffService);
  private destroyRef = inject(DestroyRef);
  private cdr = inject(ChangeDetectorRef);
  private readonly tablero = viewChild.required<ElementRef<HTMLElement>>('tablero');

  readonly pedidos = signal<Pedido[]>([]);
  readonly ahora = signal(Date.now());
  // Pedido que está pidiendo confirmación para cancelarse
  readonly confirmando = signal<number | null>(null);
  readonly motivos = MOTIVOS;
  readonly motivoElegido = signal<MotivoCancelacion | null>(null);

  // ---- Aviso de comanda nueva ----
  // Pedidos que llegaron en la última consulta: se iluminan un momento
  readonly recienLlegados = signal<ReadonlySet<number>>(new Set());
  private idsConocidos: Set<number> | null = null; // null hasta la primera carga
  readonly sonido = signal(localStorage.getItem(CLAVE_SONIDO) === '1');
  private audio: AudioContext | null = null;

  readonly columnas: Columna[] = [
    { estado: 'recibido', titulo: 'Nuevos', boton: 'Empezar a preparar' },
    { estado: 'en_preparacion', titulo: 'En preparación', boton: 'Marcar como listo' },
    { estado: 'listo', titulo: 'Para servir', boton: 'Marcar entregado' },
  ];

  // ---- Disponibilidad de platos ----
  readonly platos = signal<PlatoCocina[]>([]);
  readonly cartaAbierta = signal(false);
  // Plato que se está guardando, para desactivar su botón mientras responde el servidor
  readonly guardando = signal<number | null>(null);
  readonly agotados = computed(() => this.platos().filter((p) => !p.disponible).length);

  // [['Entradas', [...]], ['Fuertes', [...]]] en el orden en que llegan de la API
  readonly platosPorCategoria = computed(() => {
    const grupos = new Map<string, PlatoCocina[]>();
    for (const p of this.platos()) grupos.set(p.categoria, [...(grupos.get(p.categoria) ?? []), p]);
    return [...grupos.entries()];
  });

  // Agrupa los pedidos por estado una sola vez cada vez que cambia la lista
  readonly porEstado = computed(() => {
    const grupos: Record<string, Pedido[]> = {};
    for (const p of this.pedidos()) (grupos[p.estado] ??= []).push(p);
    return grupos;
  });

  ngOnInit(): void {
    timer(0, 5_000)
      .pipe(
        tap(() => this.ahora.set(Date.now())),
        switchMap(() => this.api.pedidosActivos()),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((pedidos) => {
        this.marcarRecienLlegados(pedidos);
        this.pedidos.set(pedidos);
      });

    this.cargarPlatos();
  }

  alternarSonido(): void {
    const activo = !this.sonido();
    this.sonido.set(activo);
    localStorage.setItem(CLAVE_SONIDO, activo ? '1' : '0');
    // El clic sirve de permiso para el audio; se suena una vez para que se sepa cómo es
    if (activo) this.ding();
  }

  /** Compara con la consulta anterior. En la primera carga no se avisa nada. */
  private marcarRecienLlegados(pedidos: Pedido[]): void {
    const ids = new Set(pedidos.map((p) => p.id));
    const conocidos = this.idsConocidos;
    this.idsConocidos = ids;
    if (!conocidos) return;

    const nuevos = pedidos.filter((p) => !conocidos.has(p.id)).map((p) => p.id);
    if (nuevos.length === 0) return;
    this.recienLlegados.update((s) => new Set([...s, ...nuevos]));
    setTimeout(() => this.recienLlegados.update((s) => new Set([...s].filter((id) => !nuevos.includes(id)))), 1200);
    if (this.sonido()) this.ding();
  }

  /** "Ding" corto armado con Web Audio: un tono que se apaga solo, sin archivos de sonido. */
  private ding(): void {
    try {
      this.audio ??= new AudioContext();
      const ctx = this.audio;
      if (ctx.state === 'suspended') void ctx.resume();
      const t = ctx.currentTime;
      const tono = ctx.createOscillator();
      const volumen = ctx.createGain();
      tono.type = 'sine';
      tono.frequency.setValueAtTime(1320, t);
      tono.frequency.exponentialRampToValueAtTime(880, t + 0.25);
      volumen.gain.setValueAtTime(0.0001, t);
      volumen.gain.exponentialRampToValueAtTime(0.35, t + 0.01);
      volumen.gain.exponentialRampToValueAtTime(0.0001, t + 0.6);
      tono.connect(volumen).connect(ctx.destination);
      tono.start(t);
      tono.stop(t + 0.65);
    } catch {
      // Sin Web Audio la cocina sigue funcionando, solo que en silencio
    }
  }

  abrirCarta(): void {
    this.cargarPlatos(); // por si otro cocinero cambió algo
    this.cartaAbierta.set(true);
  }

  cambiarDisponibilidad(plato: PlatoCocina): void {
    this.guardando.set(plato.id);
    this.api.cambiarDisponibilidad(plato.id, !plato.disponible).subscribe({
      next: (actualizado) => {
        this.platos.update((lista) => lista.map((p) => (p.id === actualizado.id ? actualizado : p)));
        this.guardando.set(null);
      },
      error: () => this.guardando.set(null),
    });
  }

  private cargarPlatos(): void {
    this.api.platos().subscribe((platos) => this.platos.set(platos));
  }

  minutos(pedido: Pedido): number {
    return Math.max(0, Math.floor((this.ahora() - new Date(pedido.creado).getTime()) / 60_000));
  }

  demorado(pedido: Pedido): boolean {
    return this.minutos(pedido) >= MINUTOS_ALERTA;
  }

  avanzar(pedido: Pedido): void {
    this.api.avanzarPedido(pedido.id).subscribe((actualizado) => this.reemplazar(actualizado));
  }

  pedirConfirmacion(pedido: Pedido): void {
    this.motivoElegido.set(null); // cada cancelación empieza sin motivo elegido
    this.confirmando.set(pedido.id);
  }

  cancelar(pedido: Pedido): void {
    const motivo = this.motivoElegido();
    if (!motivo) return;
    this.confirmando.set(null);
    this.api.cancelarPedido(pedido.id, motivo).subscribe((actualizado) => this.reemplazar(actualizado));
  }

  private reemplazar(actualizado: Pedido): void {
    const terminado = actualizado.estado === 'entregado' || actualizado.estado === 'cancelado';
    // Con View Transitions la comanda se desliza de una columna a la otra. La clase "moviendo"
    // da un view-transition-name a cada comanda solo durante este cambio, para no chocar con
    // el fundido entre páginas del router.
    const tablero = this.tablero().nativeElement;
    conTransicion(
      () => {
        this.pedidos.update((lista) =>
          terminado
            ? lista.filter((p) => p.id !== actualizado.id)
            : lista.map((p) => (p.id === actualizado.id ? actualizado : p)),
        );
        this.cdr.detectChanges(); // el navegador toma la foto nueva apenas vuelve esta función
      },
      () => tablero.classList.add('moviendo'),
      () => tablero.classList.remove('moviendo'),
    );
  }
}

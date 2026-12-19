import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectorRef, Component, DestroyRef, ElementRef, OnInit, computed, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { EMPTY, catchError, forkJoin, switchMap, tap, timer } from 'rxjs';

import { AvisosPersonal, AvisosPila, nuevosDesde } from '../../core/avisos';
import { EstadoPedido, Llamado, MotivoCancelacion, Pedido, PlatoCocina } from '../../core/models';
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


/** Tablero de la cocina: los pedidos pasan de columna en columna. */
@Component({
  selector: 'app-cocina',
  imports: [StaffNav, AvisosPila],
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
  // Avisos en pantalla (llamados, cancelaciones) y el sonido, con su preferencia en este navegador
  readonly avisos = new AvisosPersonal('cocina-sonido');

  // ---- Llamados de las mesas ----
  // La cocina solo los ve; los marca como atendidos el salón.
  readonly llamados = signal<Llamado[]>([]);
  private llamadosConocidos: Set<number> | null = null;
  private cancelacionesConocidas: Set<number> | null = null;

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
        // Pedidos, llamados y cancelaciones de los clientes llegan juntos en cada consulta.
        // Si una consulta falla se salta y se reintenta en la siguiente: el error no debe
        // llegar al subscribe, porque terminaría el polling y el tablero quedaría congelado.
        switchMap(() =>
          forkJoin({
            pedidos: this.api.pedidosActivos(),
            llamados: this.api.llamados(),
            cancelados: this.api.canceladosPorCliente(),
          }).pipe(catchError(() => EMPTY)),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(({ pedidos, llamados, cancelados }) => {
        // Un solo ding por consulta aunque lleguen varias cosas a la vez
        const hayNovedad = [
          this.marcarRecienLlegados(pedidos),
          this.avisarLlamados(llamados),
          this.avisarCancelaciones(cancelados),
        ].some(Boolean);
        if (hayNovedad) this.avisos.ding();
        this.pedidos.set(pedidos);
        this.llamados.set(llamados);
      });

    this.cargarPlatos();
  }

  textoLlamado(llamado: Llamado): string {
    return llamado.tipo === 'cuenta'
      ? `Mesa ${llamado.mesa_numero} pide la cuenta`
      : `Mesa ${llamado.mesa_numero} llama al mesero`;
  }

  /** Ilumina las comandas que no estaban en la consulta anterior. Devuelve si hubo alguna. */
  private marcarRecienLlegados(pedidos: Pedido[]): boolean {
    const nuevos = nuevosDesde(this.idsConocidos, pedidos).map((p) => p.id);
    this.idsConocidos = new Set(pedidos.map((p) => p.id));
    if (nuevos.length === 0) return false;
    this.recienLlegados.update((s) => new Set([...s, ...nuevos]));
    setTimeout(() => this.recienLlegados.update((s) => new Set([...s].filter((id) => !nuevos.includes(id)))), 1200);
    return true;
  }

  private avisarLlamados(llamados: Llamado[]): boolean {
    const nuevos = nuevosDesde(this.llamadosConocidos, llamados);
    this.llamadosConocidos = new Set(llamados.map((l) => l.id));
    for (const l of nuevos) this.avisos.mostrar({ tono: 'llamado', texto: this.textoLlamado(l) });
    return nuevos.length > 0;
  }

  private avisarCancelaciones(cancelados: Pedido[]): boolean {
    const nuevos = nuevosDesde(this.cancelacionesConocidas, cancelados);
    // Un pedido cancelado sigue en la lista 10 minutos: mientras esté ahí ya se conoce y no se repite el aviso
    this.cancelacionesConocidas = new Set(cancelados.map((p) => p.id));
    for (const p of nuevos) {
      this.avisos.mostrar({
        tono: 'cancelado',
        texto: `La mesa ${p.mesa_numero} canceló el pedido #${p.id}: ${p.motivo_cancelacion}`,
      });
    }
    return nuevos.length > 0;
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
    this.api.avanzarPedido(pedido.id).subscribe({
      next: (actualizado) => this.reemplazar(actualizado),
      // Por ejemplo, el cliente lo canceló justo antes: se avisa y la próxima consulta lo quita
      error: (err: HttpErrorResponse) => this.avisarError(err),
    });
  }

  pedirConfirmacion(pedido: Pedido): void {
    this.motivoElegido.set(null); // cada cancelación empieza sin motivo elegido
    this.confirmando.set(pedido.id);
  }

  cancelar(pedido: Pedido): void {
    const motivo = this.motivoElegido();
    if (!motivo) return;
    this.confirmando.set(null);
    this.api.cancelarPedido(pedido.id, motivo).subscribe({
      next: (actualizado) => this.reemplazar(actualizado),
      error: (err: HttpErrorResponse) => this.avisarError(err),
    });
  }

  private avisarError(err: HttpErrorResponse): void {
    this.avisos.mostrar({ tono: 'cancelado', texto: err.error?.detail ?? 'No se pudo cambiar el pedido.' });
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

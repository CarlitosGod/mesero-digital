import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { switchMap, tap, timer } from 'rxjs';

import { EstadoPedido, MotivoCancelacion, Pedido, PlatoCocina } from '../../core/models';
import { StaffNav } from '../../core/staff-nav';
import { StaffService } from '../../core/staff.service';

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
  imports: [StaffNav],
  templateUrl: './cocina.html',
})
export class Cocina implements OnInit {
  private api = inject(StaffService);
  private destroyRef = inject(DestroyRef);

  readonly pedidos = signal<Pedido[]>([]);
  readonly ahora = signal(Date.now());
  // Pedido que está pidiendo confirmación para cancelarse
  readonly confirmando = signal<number | null>(null);
  readonly motivos = MOTIVOS;
  readonly motivoElegido = signal<MotivoCancelacion | null>(null);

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
      .subscribe((pedidos) => this.pedidos.set(pedidos));

    this.cargarPlatos();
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
    this.pedidos.update((lista) =>
      terminado
        ? lista.filter((p) => p.id !== actualizado.id)
        : lista.map((p) => (p.id === actualizado.id ? actualizado : p)),
    );
  }
}

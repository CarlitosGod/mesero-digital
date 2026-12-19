import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { EMPTY, catchError, forkJoin, switchMap, timer } from 'rxjs';

import { AvisosPersonal, AvisosPila, nuevosDesde } from '../../core/avisos';
import { Llamado, Pedido, ResumenMesa } from '../../core/models';
import { StaffNav } from '../../core/staff-nav';
import { StaffService } from '../../core/staff.service';

/** Vista de meseros y caja: llamados pendientes y estado de cada mesa. */
@Component({
  selector: 'app-salon',
  imports: [CurrencyPipe, DatePipe, StaffNav, AvisosPila],
  templateUrl: './salon.html',
})
export class Salon implements OnInit {
  readonly api = inject(StaffService);
  private destroyRef = inject(DestroyRef);

  readonly mesas = signal<ResumenMesa[]>([]);
  readonly llamados = signal<Llamado[]>([]);
  readonly qrAbierto = signal<ResumenMesa | null>(null);
  readonly confirmando = signal<number | null>(null);
  readonly errorMesa = signal<{ id: number; texto: string } | null>(null);

  // ---- Pedidos listos para llevar a la mesa ----
  readonly listos = signal<Pedido[]>([]);
  readonly entregando = signal<number | null>(null);
  readonly errorListo = signal<{ id: number; texto: string } | null>(null);
  private listosConocidos: Set<number> | null = null; // null hasta la primera carga
  // Avisos en pantalla y el sonido, con su propia preferencia en este navegador
  readonly avisos = new AvisosPersonal('salon-sonido');

  ngOnInit(): void {
    // forkJoin espera las dos peticiones y entrega ambos resultados juntos
    timer(0, 5_000)
      .pipe(
        // Si una consulta falla se salta y se reintenta en la siguiente (sin terminar el polling)
        switchMap(() =>
          forkJoin({ mesas: this.api.mesas(), llamados: this.api.llamados(), activos: this.api.pedidosActivos() }).pipe(
            catchError(() => EMPTY),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(({ mesas, llamados, activos }) => {
        this.mesas.set(mesas);
        this.llamados.set(llamados);
        this.actualizarListos(activos.filter((p) => p.estado === 'listo'));
      });
  }

  platos(pedido: Pedido): string[] {
    return pedido.items.map((i) => `${i.cantidad} × ${i.plato_nombre}${i.comentario ? ` (${i.comentario})` : ''}`);
  }

  /** Avisa de los pedidos que pasaron a "listo" desde la consulta anterior (no en la primera carga). */
  private actualizarListos(listos: Pedido[]): void {
    const nuevos = nuevosDesde(this.listosConocidos, listos);
    this.listosConocidos = new Set(listos.map((p) => p.id));
    this.listos.set(listos);
    for (const p of nuevos) {
      this.avisos.mostrar({
        tono: 'listo',
        texto: `Pedido #${p.id} de la mesa ${p.mesa_numero} listo para servir`,
        lineas: this.platos(p),
      });
    }
    if (nuevos.length > 0) this.avisos.ding();
  }

  entregar(pedido: Pedido): void {
    this.entregando.set(pedido.id);
    this.errorListo.set(null);
    this.api.avanzarPedido(pedido.id).subscribe({
      next: () => {
        this.entregando.set(null);
        this.listos.update((l) => l.filter((p) => p.id !== pedido.id));
      },
      error: (err: HttpErrorResponse) => {
        this.entregando.set(null);
        this.errorListo.set({ id: pedido.id, texto: err.error?.detail ?? 'No se pudo marcar como entregado.' });
      },
    });
  }

  atender(llamado: Llamado): void {
    this.api.atenderLlamado(llamado.id).subscribe(() => {
      this.llamados.update((l) => l.filter((x) => x.id !== llamado.id));
      this.mesas.update((ms) =>
        ms.map((m) =>
          m.numero === llamado.mesa_numero
            ? { ...m, llamados: m.llamados.filter((t) => t !== llamado.tipo) }
            : m,
        ),
      );
    });
  }

  cobrar(mesa: ResumenMesa): void {
    this.confirmando.set(null);
    this.errorMesa.set(null);
    this.api.cerrarMesa(mesa.id).subscribe({
      next: () => {
        this.mesas.update((ms) =>
          ms.map((m) => (m.id === mesa.id ? { ...m, pedidos_abiertos: 0, total: '0', llamados: [] } : m)),
        );
        this.llamados.update((l) => l.filter((x) => x.mesa_numero !== mesa.numero));
      },
      error: (err: HttpErrorResponse) =>
        this.errorMesa.set({ id: mesa.id, texto: err.error?.detail ?? 'No se pudo cerrar la mesa.' }),
    });
  }
}

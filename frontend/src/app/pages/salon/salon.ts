import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { forkJoin, switchMap, timer } from 'rxjs';

import { Llamado, ResumenMesa } from '../../core/models';
import { StaffNav } from '../../core/staff-nav';
import { StaffService } from '../../core/staff.service';

/** Vista de meseros y caja: llamados pendientes y estado de cada mesa. */
@Component({
  selector: 'app-salon',
  imports: [CurrencyPipe, DatePipe, StaffNav],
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

  ngOnInit(): void {
    // forkJoin espera las dos peticiones y entrega ambos resultados juntos
    timer(0, 5_000)
      .pipe(
        switchMap(() => forkJoin({ mesas: this.api.mesas(), llamados: this.api.llamados() })),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(({ mesas, llamados }) => {
        this.mesas.set(mesas);
        this.llamados.set(llamados);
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

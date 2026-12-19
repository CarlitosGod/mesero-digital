import { Injectable, computed, signal } from '@angular/core';

import { ItemCarrito, Plato } from './models';

/**
 * Carrito del cliente hecho con signals.
 * `items` guarda el estado y `total` / `cantidadTotal` se recalculan solos cuando cambia.
 */
@Injectable({ providedIn: 'root' })
export class CarritoService {
  readonly items = signal<ItemCarrito[]>([]);

  readonly cantidadTotal = computed(() => this.items().reduce((n, i) => n + i.cantidad, 0));

  readonly total = computed(() =>
    this.items().reduce((suma, i) => suma + Number(i.plato.precio) * i.cantidad, 0),
  );

  cantidadDe(platoId: number): number {
    return this.items().find((i) => i.plato.id === platoId)?.cantidad ?? 0;
  }

  agregar(plato: Plato): void {
    this.items.update((items) => {
      const existe = items.find((i) => i.plato.id === plato.id);
      if (existe) {
        return items.map((i) => (i.plato.id === plato.id ? { ...i, cantidad: i.cantidad + 1 } : i));
      }
      return [...items, { plato, cantidad: 1, comentario: '' }];
    });
  }

  quitar(platoId: number): void {
    this.items.update((items) =>
      items
        .map((i) => (i.plato.id === platoId ? { ...i, cantidad: i.cantidad - 1 } : i))
        .filter((i) => i.cantidad > 0),
    );
  }

  comentar(platoId: number, comentario: string): void {
    this.items.update((items) => items.map((i) => (i.plato.id === platoId ? { ...i, comentario } : i)));
  }

  /** Saca del carrito los platos que ya no están en la carta. Devuelve sus nombres. */
  quitarNoDisponibles(idsDisponibles: Set<number>): string[] {
    const fuera = this.items().filter((i) => !idsDisponibles.has(i.plato.id));
    if (fuera.length) this.items.update((items) => items.filter((i) => idsDisponibles.has(i.plato.id)));
    return fuera.map((i) => i.plato.nombre);
  }

  /** Pone al día los platos del carrito (por ejemplo, si cambió el precio en la carta). */
  actualizarPlatos(platos: Plato[]): void {
    const porId = new Map(platos.map((p) => [p.id, p]));
    if (!this.items().some((i) => porId.has(i.plato.id) && porId.get(i.plato.id) !== i.plato)) return;
    this.items.update((items) => items.map((i) => ({ ...i, plato: porId.get(i.plato.id) ?? i.plato })));
  }

  vaciar(): void {
    this.items.set([]);
  }
}

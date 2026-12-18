import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, OnInit, computed, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { switchMap, timer } from 'rxjs';

import { CarritoService } from '../../core/carrito.service';
import { ClienteService } from '../../core/cliente.service';
import { Categoria, CuentaMesa, EstadoPedido, Mesa, TipoLlamado } from '../../core/models';

type Vista = 'carta' | 'cuenta';

// Pasos que ve el cliente en "Mi cuenta". Es una secuencia real, por eso se muestra como progreso.
const PASOS: { estado: EstadoPedido; texto: string }[] = [
  { estado: 'recibido', texto: 'Recibido' },
  { estado: 'en_preparacion', texto: 'En cocina' },
  { estado: 'listo', texto: 'Listo' },
  { estado: 'entregado', texto: 'En tu mesa' },
];

/** Página que abre el cliente al escanear el QR de su mesa. */
@Component({
  selector: 'app-mesa',
  imports: [CurrencyPipe, FormsModule],
  templateUrl: './mesa.html',
})
export class MesaPage implements OnInit {
  // Viene de la URL /mesa/:token gracias a withComponentInputBinding()
  readonly token = input.required<string>();

  private api = inject(ClienteService);
  private destroyRef = inject(DestroyRef);
  readonly carrito = inject(CarritoService);

  readonly pasos = PASOS;
  readonly mesa = signal<Mesa | null>(null);
  readonly categorias = signal<Categoria[]>([]);
  readonly cuenta = signal<CuentaMesa>({ pedidos: [], total: '0' });
  readonly vista = signal<Vista>('carta');
  readonly carritoAbierto = signal(false);
  readonly enviando = signal(false);
  readonly error = signal<string | null>(null);
  readonly aviso = signal<string | null>(null);
  // Llamados enviados hace poco. Mientras estén aquí el botón muestra que ya se avisó.
  readonly llamadosEnviados = signal<TipoLlamado[]>([]);
  nota = '';

  readonly pedidosEnCurso = computed(
    () => this.cuenta().pedidos.filter((p) => p.estado !== 'entregado' && p.estado !== 'cancelado').length,
  );

  ngOnInit(): void {
    this.api.mesa(this.token()).subscribe({
      next: (mesa) => this.mesa.set(mesa),
      error: () => this.error.set('Este código QR no corresponde a ninguna mesa activa.'),
    });

    this.recargarCarta();

    // Consulta la cuenta cada 10 segundos para que el cliente vea cómo avanza su pedido.
    timer(0, 10_000)
      .pipe(
        switchMap(() => this.api.cuenta(this.token())),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe({ next: (c) => this.cuenta.set(c), error: () => {} });
  }

  pasoActual(estado: EstadoPedido): number {
    return PASOS.findIndex((p) => p.estado === estado);
  }

  irACategoria(id: number): void {
    document.getElementById(`cat-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  enviarPedido(): void {
    if (this.carrito.items().length === 0 || this.enviando()) return;
    this.enviando.set(true);

    this.api.enviarPedido(this.token(), this.carrito.items(), this.nota).subscribe({
      next: (pedido) => {
        this.carrito.vaciar();
        this.nota = '';
        this.carritoAbierto.set(false);
        this.enviando.set(false);
        this.cuenta.update((c) => ({
          pedidos: [...c.pedidos, pedido],
          total: String(Number(c.total) + Number(pedido.total)),
        }));
        this.vista.set('cuenta');
        window.scrollTo({ top: 0 });
        this.mostrarAviso(`Pedido #${pedido.id} enviado a la cocina`);
      },
      error: (err: HttpErrorResponse) => {
        this.enviando.set(false);
        this.mostrarAviso(this.mensajeDeError(err));
        // Lo más común es que la cocina haya agotado un plato mientras el cliente elegía:
        // se recarga la carta y se saca ese plato del carrito.
        if (err.status === 400) this.recargarCarta();
      },
    });
  }

  yaLlamado(tipo: TipoLlamado): boolean {
    return this.llamadosEnviados().includes(tipo);
  }

  llamar(tipo: TipoLlamado): void {
    if (this.yaLlamado(tipo)) return;
    this.api.llamar(this.token(), tipo).subscribe({
      next: () => {
        this.llamadosEnviados.update((l) => [...l, tipo]);
        this.mostrarAviso(tipo === 'cuenta' ? 'Ya te llevan la cuenta' : 'Un mesero viene en camino');
        // Pasado un minuto se puede volver a llamar
        setTimeout(() => this.llamadosEnviados.update((l) => l.filter((t) => t !== tipo)), 60_000);
      },
      error: () => this.mostrarAviso('No se pudo enviar el aviso. Revisa tu conexión e intenta de nuevo.'),
    });
  }

  private recargarCarta(): void {
    this.api.menu().subscribe((cats) => {
      this.categorias.set(cats);
      this.carrito.quitarNoDisponibles(new Set(cats.flatMap((c) => c.platos.map((p) => p.id))));
    });
  }

  private mostrarAviso(texto: string): void {
    this.aviso.set(texto);
    setTimeout(() => this.aviso.set(null), 4000);
  }

  private mensajeDeError(err: HttpErrorResponse): string {
    // DRF devuelve los errores de validación anidados; se busca el primer texto legible.
    const buscar = (v: unknown): string | null => {
      if (typeof v === 'string') return v;
      if (Array.isArray(v)) return v.map(buscar).find(Boolean) ?? null;
      if (v && typeof v === 'object') return Object.values(v).map(buscar).find(Boolean) ?? null;
      return null;
    };
    return buscar(err.error) ?? 'No se pudo enviar el pedido. Intenta de nuevo.';
  }
}

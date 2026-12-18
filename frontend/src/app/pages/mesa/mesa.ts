import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, ElementRef, OnInit, computed, inject, input, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { map, switchMap, timer } from 'rxjs';

import { CarritoService } from '../../core/carrito.service';
import { ClienteService } from '../../core/cliente.service';
import { Categoria, CuentaMesa, EstadoPedido, Mesa, Pedido, Plato, TipoLlamado } from '../../core/models';
import { reducirMovimiento } from '../../core/movimiento';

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
  // Siluetas de la carta mientras carga: 2 categorías con 3 y 2 platos
  readonly esqueleto = [[1, 2, 3], [1, 2]];
  // Barra "Revisar pedido": destino del punto que vuela al agregar un plato
  private readonly barraCarrito = viewChild<ElementRef<HTMLElement>>('barraCarrito');
  // Último pedido enviado desde este celular: solo esa comanda sale "impresa" en Mi cuenta
  readonly ultimoEnviado = signal<number | null>(null);
  readonly mesa = signal<Mesa | null>(null);
  readonly categorias = signal<Categoria[]>([]);
  readonly cuenta = signal<CuentaMesa>({ pedidos: [], total: '0', llamados_pendientes: [] });
  readonly vista = signal<Vista>('carta');
  readonly carritoAbierto = signal(false);
  readonly enviando = signal(false);
  readonly error = signal<string | null>(null);
  readonly aviso = signal<string | null>(null);
  // Llamados sin atender. Lo decide el servidor en cada consulta de la cuenta; al tocar el botón
  // se marca enseguida y la siguiente consulta lo confirma o lo libera.
  readonly llamadosEnviados = signal<TipoLlamado[]>([]);
  // Llamados cuyo POST sigue en camino, y la hora en que el servidor confirmó cada uno.
  // Sirven para que una consulta que salió antes del llamado no apague el botón por error.
  private llamadosEnVuelo = new Set<TipoLlamado>();
  private llamadosConfirmadosEn = new Map<TipoLlamado, number>();
  nota = '';

  // ---- Cancelar un pedido que la cocina todavía no empezó ----
  readonly cancelando = signal<number | null>(null); // pedido con el campo de motivo abierto
  readonly enviandoCancelacion = signal(false);
  readonly errorCancelacion = signal<{ id: number; texto: string } | null>(null);
  motivoCancelacion = '';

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
        switchMap(() => {
          const pedidaEn = Date.now();
          return this.api.cuenta(this.token()).pipe(map((c) => ({ c, pedidaEn })));
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe({
        next: ({ c, pedidaEn }) => {
          this.cuenta.set(c);
          this.sincronizarLlamados(c.llamados_pendientes, pedidaEn);
        },
        error: () => {},
      });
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
        this.ultimoEnviado.set(pedido.id);
        // Pasada la animación se olvida, para que no se repita al volver a la pestaña
        setTimeout(() => this.ultimoEnviado.set(null), 1000);
        this.cuenta.update((c) => ({
          ...c,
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

  /** Agrega el plato al carrito y lanza un punto naranja desde el botón hasta la barra del pedido. */
  agregar(plato: Plato, evento: MouseEvent): void {
    // Se mide antes de agregar: "Agregar" se cambia por el contador apenas se actualiza la vista
    const origen = (evento.currentTarget as HTMLElement).getBoundingClientRect();
    this.carrito.agregar(plato);
    this.volarAlCarrito(origen);
  }

  private volarAlCarrito(origen: DOMRect): void {
    if (reducirMovimiento()) return;
    const barra = this.barraCarrito()?.nativeElement.getBoundingClientRect();
    // Con el primer plato la barra aún no existe: el punto va al centro inferior de la pantalla
    const destinoX = barra ? barra.left + barra.width / 2 : window.innerWidth / 2;
    const destinoY = barra ? barra.top + barra.height / 2 : window.innerHeight - 40;
    const x0 = origen.left + origen.width / 2;
    const y0 = origen.top + origen.height / 2;

    // Dos capas: la de afuera se mueve en X a ritmo parejo y la de adentro en Y con una curva
    // que primero sube y luego cae. Juntas dibujan un arco.
    const capaX = document.createElement('div');
    capaX.className = 'punto-vuelo';
    capaX.style.left = `${x0}px`;
    capaX.style.top = `${y0}px`;
    const punto = document.createElement('span');
    capaX.appendChild(punto);
    document.body.appendChild(capaX);

    const duracion = 400;
    capaX.animate([{ transform: 'translateX(0)' }, { transform: `translateX(${destinoX - x0}px)` }], {
      duration: duracion,
      easing: 'linear',
      fill: 'forwards',
    });
    capaX.animate([{ opacity: 1 }, { opacity: 1, offset: 0.75 }, { opacity: 0 }], { duration: duracion, fill: 'forwards' });
    punto
      .animate([{ transform: 'translateY(0)' }, { transform: `translateY(${destinoY - y0}px)` }], {
        duration: duracion,
        easing: 'cubic-bezier(.35, -0.9, .75, 1)',
        fill: 'forwards',
      })
      .finished.finally(() => capaX.remove());
  }

  abrirCancelacion(pedido: Pedido): void {
    this.motivoCancelacion = '';
    this.errorCancelacion.set(null);
    this.cancelando.set(pedido.id);
  }

  motivoValido(): boolean {
    return this.motivoCancelacion.trim().length >= 3;
  }

  confirmarCancelacion(pedido: Pedido): void {
    if (!this.motivoValido() || this.enviandoCancelacion()) return;
    this.enviandoCancelacion.set(true);
    this.api.cancelarPedido(this.token(), pedido.id, this.motivoCancelacion.trim()).subscribe({
      next: (cancelado) => {
        this.enviandoCancelacion.set(false);
        this.cancelando.set(null);
        this.reemplazarPedido(cancelado);
        this.mostrarAviso(`Cancelaste el pedido #${pedido.id}`);
      },
      error: (err: HttpErrorResponse) => {
        this.enviandoCancelacion.set(false);
        this.cancelando.set(null);
        // Si la cocina se adelantó, el servidor manda el pedido con su estado real
        if (err.error?.pedido) this.reemplazarPedido(err.error.pedido as Pedido);
        this.errorCancelacion.set({
          id: pedido.id,
          texto: err.error?.detail ?? err.error?.motivo?.[0] ?? 'No se pudo cancelar el pedido. Intenta de nuevo.',
        });
      },
    });
  }

  /** Cambia un pedido de la cuenta por su versión nueva; los cancelados dejan de sumar al total. */
  private reemplazarPedido(nuevo: Pedido): void {
    this.cuenta.update((c) => {
      const pedidos = c.pedidos.map((p) => (p.id === nuevo.id ? nuevo : p));
      const total = pedidos.filter((p) => p.estado !== 'cancelado').reduce((s, p) => s + Number(p.total), 0);
      return { ...c, pedidos, total: String(total) };
    });
  }

  yaLlamado(tipo: TipoLlamado): boolean {
    return this.llamadosEnviados().includes(tipo);
  }

  llamar(tipo: TipoLlamado): void {
    if (this.yaLlamado(tipo)) return;
    // Se marca de una vez para que el cliente vea respuesta sin esperar a la siguiente consulta.
    this.llamadosEnVuelo.add(tipo);
    this.llamadosEnviados.update((l) => [...l, tipo]);
    this.api.llamar(this.token(), tipo).subscribe({
      next: () => {
        this.llamadosEnVuelo.delete(tipo);
        this.llamadosConfirmadosEn.set(tipo, Date.now());
        this.mostrarAviso(tipo === 'cuenta' ? 'Ya te llevan la cuenta' : 'Un mesero viene en camino');
      },
      error: () => {
        this.llamadosEnVuelo.delete(tipo);
        this.llamadosEnviados.update((l) => l.filter((t) => t !== tipo));
        this.mostrarAviso('No se pudo enviar el aviso. Revisa tu conexión e intenta de nuevo.');
      },
    });
  }

  /** Aplica lo que dice el servidor, salvo los llamados que salieron después de pedir esta cuenta. */
  private sincronizarLlamados(delServidor: TipoLlamado[], pedidaEn: number): void {
    const recientes = [...this.llamadosEnVuelo];
    for (const [tipo, en] of this.llamadosConfirmadosEn) {
      if (en >= pedidaEn) recientes.push(tipo);
      else this.llamadosConfirmadosEn.delete(tipo);
    }
    this.llamadosEnviados.set([...new Set([...delServidor, ...recientes])]);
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

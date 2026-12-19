import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { GestionService, erroresDelServidor } from '../../core/gestion.service';
import { MesaGestion } from '../../core/models';

/** Pestaña Mesas de Gestión: crear, activar o desactivar, y ver o imprimir el QR. */
@Component({
  selector: 'app-mesas-gestion',
  imports: [FormsModule],
  template: `
    <div class="gestion-cab">
      <h2>Mesas</h2>
    </div>

    @if (puedeEditar()) {
      <form class="nueva-mesa" (ngSubmit)="crear()" novalidate>
        <label>
          Número
          <input name="numero" type="number" inputmode="numeric" min="1" [(ngModel)]="numero" [attr.aria-invalid]="!!errores()['numero']" />
        </label>
        <label>
          Puestos
          <input name="capacidad" type="number" inputmode="numeric" min="1" max="50" [(ngModel)]="capacidad" [attr.aria-invalid]="!!errores()['capacidad']" />
        </label>
        <button class="btn" [disabled]="guardando()">Crear mesa</button>
        @for (e of listaErrores(); track e) {
          <p class="error" role="alert">{{ e }}</p>
        }
      </form>
    }

    <div class="tabla-envoltura">
      <table class="tabla-datos tabla-mesas">
        <thead>
          <tr><th scope="col">Mesa</th><th scope="col" class="num">Puestos</th><th scope="col">Estado</th><th scope="col"><span class="sr-only">Acciones</span></th></tr>
        </thead>
        <tbody>
          @for (m of mesas(); track m.id) {
            <tr [class.no-disponible]="!m.activa">
              <td><strong>{{ m.numero }}</strong></td>
              <td class="num">{{ m.capacidad }}</td>
              <td>
                @if (puedeEditar()) {
                  <button
                    class="interruptor"
                    role="switch"
                    [attr.aria-checked]="m.activa"
                    [attr.aria-label]="'Mesa ' + m.numero + ' activa'"
                    [disabled]="cambiando() === m.id"
                    (click)="alternar(m)"
                  >
                    <span class="interruptor-pista" aria-hidden="true"></span>
                    <span class="interruptor-texto">{{ m.activa ? 'Activa' : 'Inactiva' }}</span>
                  </button>
                } @else {
                  {{ m.activa ? 'Activa' : 'Inactiva' }}
                }
                @if (errorMesa()?.id === m.id) {
                  <p class="error" role="alert">{{ errorMesa()?.texto }}</p>
                }
              </td>
              <td class="acciones">
                @if (confirmandoBorrar() === m.id) {
                  <span class="confirmar-fila">
                    ¿Borrar la mesa {{ m.numero }}?
                    <button class="btn-peligro" [disabled]="borrando() === m.id" (click)="borrar(m)">Sí, borrar</button>
                    <button class="btn-texto" (click)="confirmandoBorrar.set(null)">No</button>
                  </span>
                } @else {
                  <button class="btn-texto" (click)="qrAbierto.set(m)">Ver QR</button>
                  @if (puedeEditar()) {
                    <button class="btn-texto texto-peligro" (click)="pedirBorrar(m)" [attr.aria-label]="'Borrar mesa ' + m.numero">
                      Borrar
                    </button>
                  }
                }
              </td>
            </tr>
          } @empty {
            <tr><td colspan="4" class="suave">Todavía no hay mesas.</td></tr>
          }
        </tbody>
      </table>
    </div>
    <p class="suave">
      Una mesa inactiva no aparece en el salón y su QR deja de abrir la carta. Solo se puede borrar una mesa
      que nunca tuvo pedidos; si ya tuvo, desactívala.
    </p>

    <!-- El mismo QR del salón, con un enlace para imprimirlo -->
    @if (qrAbierto(); as mesa) {
      <div class="fondo" animate.enter="fundido-entrada" animate.leave="fundido-salida" (click)="qrAbierto.set(null)"></div>
      <aside class="panel panel-qr" animate.leave="panel-salida" role="dialog" aria-modal="true" aria-labelledby="t-qr-gestion">
        <div class="marcador"><span>Mesa</span><strong>{{ mesa.numero }}</strong></div>
        <h2 id="t-qr-gestion" class="sr-only">QR de la mesa {{ mesa.numero }}</h2>
        <img class="qr" [src]="api.qrUrl(mesa.token)" alt="Código QR de la mesa {{ mesa.numero }}" />
        <p class="suave">Imprímelo y ponlo en la mesa. Al escanearlo, el cliente ve la carta.</p>
        <a class="btn-claro" [href]="api.qrUrl(mesa.token)" target="_blank" rel="noopener">Abrir para imprimir</a>
        <a [href]="'/mesa/' + mesa.token" target="_blank" rel="noopener">Abrir la vista del cliente</a>
        <button class="btn-texto" (click)="qrAbierto.set(null)">Cerrar</button>
      </aside>
    }
  `,
})
export class MesasGestion implements OnInit {
  readonly api = inject(GestionService);
  readonly puedeEditar = input(false);

  readonly mesas = signal<MesaGestion[]>([]);
  readonly qrAbierto = signal<MesaGestion | null>(null);
  readonly guardando = signal(false);
  readonly cambiando = signal<number | null>(null);
  readonly errores = signal<Record<string, string>>({});
  readonly errorGeneral = signal<string | null>(null);
  readonly errorMesa = signal<{ id: number; texto: string } | null>(null);
  readonly confirmandoBorrar = signal<number | null>(null);
  readonly borrando = signal<number | null>(null);
  numero: number | null = null;
  capacidad = 4;

  ngOnInit(): void {
    this.api.mesas().subscribe((m) => {
      this.mesas.set(m);
      this.numero = Math.max(0, ...m.map((x) => x.numero)) + 1; // sugiere el siguiente número libre
    });
  }

  listaErrores(): string[] {
    return [...Object.values(this.errores()), ...(this.errorGeneral() ? [this.errorGeneral()!] : [])];
  }

  crear(): void {
    const numero = Number(this.numero);
    const capacidad = Number(this.capacidad);
    const errores: Record<string, string> = {};
    if (!Number.isInteger(numero) || numero < 1) errores['numero'] = 'Escribe el número de la mesa (1 o más).';
    else if (this.mesas().some((m) => m.numero === numero)) errores['numero'] = 'Ya existe una mesa con ese número.';
    if (!Number.isInteger(capacidad) || capacidad < 1 || capacidad > 50) errores['capacidad'] = 'Los puestos deben estar entre 1 y 50.';
    this.errores.set(errores);
    this.errorGeneral.set(null);
    if (Object.keys(errores).length > 0) return;

    this.guardando.set(true);
    this.api.crearMesa(numero, capacidad).subscribe({
      next: (mesa) => {
        this.guardando.set(false);
        this.mesas.update((l) => [...l, mesa].sort((a, b) => a.numero - b.numero));
        this.numero = numero + 1;
      },
      error: (err: HttpErrorResponse) => {
        this.guardando.set(false);
        const { campos, general } = erroresDelServidor(err);
        this.errores.set(campos);
        this.errorGeneral.set(general);
      },
    });
  }

  pedirBorrar(mesa: MesaGestion): void {
    this.errorMesa.set(null);
    this.confirmandoBorrar.set(mesa.id);
  }

  borrar(mesa: MesaGestion): void {
    this.borrando.set(mesa.id);
    this.api.borrarMesa(mesa.id).subscribe({
      next: () => {
        this.borrando.set(null);
        this.confirmandoBorrar.set(null);
        this.mesas.update((l) => l.filter((m) => m.id !== mesa.id));
      },
      error: (err: HttpErrorResponse) => {
        // Lo normal: la mesa ya tuvo pedidos. El mensaje del servidor sugiere desactivarla.
        this.borrando.set(null);
        this.confirmandoBorrar.set(null);
        this.errorMesa.set({ id: mesa.id, texto: erroresDelServidor(err).general ?? 'No se pudo borrar la mesa.' });
      },
    });
  }

  alternar(mesa: MesaGestion): void {
    this.cambiando.set(mesa.id);
    this.errorMesa.set(null);
    this.api.cambiarMesa(mesa.id, !mesa.activa).subscribe({
      next: (nueva) => {
        this.cambiando.set(null);
        this.mesas.update((l) => l.map((m) => (m.id === nueva.id ? nueva : m)));
      },
      error: (err: HttpErrorResponse) => {
        this.cambiando.set(null);
        this.errorMesa.set({ id: mesa.id, texto: erroresDelServidor(err).general ?? 'No se pudo cambiar la mesa.' });
      },
    });
  }
}

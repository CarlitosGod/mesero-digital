import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { GestionService } from '../../core/gestion.service';
import { Estadisticas } from '../../core/models';
import { DatoBarra, GraficaBarras } from './grafica-barras';

type Rango = 7 | 30 | 90 | 'personalizado';

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const pesos = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 });

/** AAAA-MM-DD de una fecha local (sin pasar por UTC, que en la noche ya es otro día). */
function isoLocal(fecha: Date): string {
  const mm = String(fecha.getMonth() + 1).padStart(2, '0');
  const dd = String(fecha.getDate()).padStart(2, '0');
  return `${fecha.getFullYear()}-${mm}-${dd}`;
}

function haceDias(dias: number): string {
  const f = new Date();
  f.setDate(f.getDate() - (dias - 1));
  return isoLocal(f);
}

function pedidosTexto(n: number): string {
  return `${n} ${n === 1 ? 'pedido' : 'pedidos'}`;
}

@Component({
  selector: 'app-estadisticas-gestion',
  imports: [CurrencyPipe, DatePipe, FormsModule, GraficaBarras],
  template: `
    <div class="rango" role="group" aria-label="Rango de fechas">
      @for (r of rangos; track r.valor) {
        <button class="chip" [class.activa]="rango() === r.valor" [attr.aria-pressed]="rango() === r.valor" (click)="elegir(r.valor)">
          {{ r.texto }}
        </button>
      }
      @if (rango() === 'personalizado') {
        <div class="rango-fechas">
          <label>Desde <input type="date" [(ngModel)]="desde" [max]="hasta" /></label>
          <label>Hasta <input type="date" [(ngModel)]="hasta" [min]="desde" /></label>
          <button class="btn" (click)="cargar()">Ver</button>
        </div>
      }
    </div>

    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }

    @if (datos(); as d) {
      <p class="suave rango-texto">
        Del {{ d.desde | date: 'd MMM y' }} al {{ d.hasta | date: 'd MMM y' }} · solo pedidos no cancelados
        @if (cargando()) { · actualizando… }
      </p>

      <div class="cifras">
        <div class="cifra"><span>Total vendido</span><strong>{{ d.resumen.total | currency: 'COP' : 'symbol-narrow' : '1.0-0' }}</strong></div>
        <div class="cifra"><span>Pedidos</span><strong>{{ d.resumen.pedidos }}</strong></div>
        <div class="cifra"><span>Ticket promedio</span><strong>{{ d.resumen.ticket_promedio | currency: 'COP' : 'symbol-narrow' : '1.0-0' }}</strong></div>
      </div>

      @if (d.resumen.pedidos === 0) {
        <p class="vacio-stats">No hay pedidos en este rango de fechas. Prueba con un rango más amplio.</p>
      } @else {
        <div class="graficas">
          <app-grafica-barras
            class="grafica-ancha"
            titulo="Ventas por día"
            columna="Día"
            medida="Ventas"
            [datos]="ventasPorDia()"
            [formatoMaximo]="formatoPesos"
          />
          <app-grafica-barras titulo="Pedidos por día de la semana" columna="Día" medida="Pedidos" [datos]="porSemana()" />
          <app-grafica-barras titulo="Pedidos por hora" columna="Hora" medida="Pedidos" [datos]="porHora()" />
        </div>

        <section class="tabla-platos" aria-labelledby="t-top">
          <h3 id="t-top">Platos más pedidos</h3>
          <div class="tabla-envoltura">
            <table class="tabla-datos">
              <thead>
                <tr><th scope="col">#</th><th scope="col">Plato</th><th scope="col" class="num">Cantidad</th><th scope="col" class="num">Ingresos</th></tr>
              </thead>
              <tbody>
                @for (p of d.platos_mas_pedidos; track p.plato; let i = $index) {
                  <tr>
                    <td class="suave">{{ i + 1 }}</td>
                    <td>{{ p.nombre }}</td>
                    <td class="num">{{ p.cantidad }}</td>
                    <td class="num">{{ p.ingresos | currency: 'COP' : 'symbol-narrow' : '1.0-0' }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }

      <section class="cancelaciones" aria-labelledby="t-canc">
        <h3 id="t-canc">Cancelaciones: {{ d.cancelaciones.cantidad }}</h3>
        @for (c of d.cancelaciones.recientes; track c.id) {
          <p class="cancelacion">
            <span class="suave">{{ c.fecha | date: 'd MMM, h:mm a' }} · Mesa {{ c.mesa_numero }} · {{ c.cancelado_por === 'cliente' ? 'Cliente' : 'Cocina' }}</span>
            {{ c.motivo || 'Sin motivo' }}
          </p>
        } @empty {
          <p class="suave">No hubo cancelaciones en este rango.</p>
        }
      </section>
    } @else if (!error()) {
      <p class="suave cargando">Cargando estadísticas…</p>
    }
  `,
})
export class EstadisticasGestion implements OnInit {
  private api = inject(GestionService);

  readonly rangos: { valor: Rango; texto: string }[] = [
    { valor: 7, texto: '7 días' },
    { valor: 30, texto: '30 días' },
    { valor: 90, texto: '90 días' },
    { valor: 'personalizado', texto: 'Personalizado' },
  ];
  readonly rango = signal<Rango>(30);
  readonly datos = signal<Estadisticas | null>(null);
  readonly cargando = signal(false);
  readonly error = signal<string | null>(null);
  desde = haceDias(30);
  hasta = isoLocal(new Date());
  readonly formatoPesos = (v: number) => pesos.format(v);

  readonly ventasPorDia = computed<DatoBarra[]>(() =>
    (this.datos()?.por_dia ?? []).map((d) => {
      const [, m, dia] = d.fecha.split('-').map(Number);
      const valor = Number(d.ingresos);
      return {
        etiqueta: `${dia} ${MESES[m - 1]} · ${pedidosTexto(d.pedidos)}`,
        corta: String(dia),
        valor,
        texto: pesos.format(valor),
      };
    }),
  );

  readonly porSemana = computed<DatoBarra[]>(() =>
    (this.datos()?.por_dia_semana ?? []).map((d) => ({
      etiqueta: d.dia,
      corta: d.dia.slice(0, 3),
      valor: d.pedidos,
      texto: pedidosTexto(d.pedidos),
    })),
  );

  readonly porHora = computed<DatoBarra[]>(() =>
    (this.datos()?.por_hora ?? []).map((d) => ({
      etiqueta: `${d.hora}:00 a ${d.hora}:59`,
      corta: String(d.hora),
      valor: d.pedidos,
      texto: pedidosTexto(d.pedidos),
    })),
  );

  ngOnInit(): void {
    this.cargar();
  }

  elegir(rango: Rango): void {
    this.rango.set(rango);
    if (rango === 'personalizado') return; // espera a que elija las fechas y toque "Ver"
    this.desde = haceDias(rango);
    this.hasta = isoLocal(new Date());
    this.cargar();
  }

  cargar(): void {
    if (!this.desde || !this.hasta) {
      this.error.set('Elige las dos fechas.');
      return;
    }
    this.cargando.set(true);
    this.error.set(null);
    this.api.estadisticas(this.desde, this.hasta).subscribe({
      next: (d) => {
        this.datos.set(d);
        this.cargando.set(false);
      },
      error: (err: HttpErrorResponse) => {
        this.cargando.set(false);
        this.error.set(err.error?.detail ?? 'No se pudieron cargar las estadísticas.');
      },
    });
  }
}

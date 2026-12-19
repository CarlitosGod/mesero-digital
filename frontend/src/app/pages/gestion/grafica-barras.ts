import { Component, computed, input, signal } from '@angular/core';

export interface DatoBarra {
  etiqueta: string; // nombre completo, para el tooltip y la tabla ("Viernes 12 de diciembre")
  corta: string; // lo que va bajo la barra ("12")
  valor: number;
  texto: string; // el valor ya formateado ("$ 380.000", "14 pedidos")
}

/**
 * Columnas hechas con CSS, de una sola serie (por eso no lleva leyenda). Cada columna tiene
 * su tooltip al pasar el mouse o enfocarla con el teclado, y se puede ver todo como tabla.
 */
@Component({
  selector: 'app-grafica-barras',
  template: `
    <figure class="grafica">
      <figcaption class="grafica-cab">
        <h3>{{ titulo() }}</h3>
        <button class="btn-texto" (click)="verTabla.set(!verTabla())" [attr.aria-pressed]="verTabla()">
          {{ verTabla() ? 'Ver gráfica' : 'Ver tabla' }}
        </button>
      </figcaption>

      @if (verTabla()) {
        <div class="tabla-envoltura">
          <table class="tabla-datos">
            <thead>
              <tr><th scope="col">{{ columna() }}</th><th scope="col" class="num">{{ medida() }}</th></tr>
            </thead>
            <tbody>
              @for (d of datos(); track $index) {
                <tr><td>{{ d.etiqueta }}</td><td class="num">{{ d.texto }}</td></tr>
              }
            </tbody>
          </table>
        </div>
      } @else {
        <div class="grafica-area">
          <!-- Línea guía con el máximo: sirve de escala sin llenar la gráfica de números -->
          <div class="grafica-guia" aria-hidden="true"><span>{{ textoMaximo() }}</span></div>
          <div class="barras" role="list" [attr.aria-label]="titulo()" (mouseleave)="activa.set(null)">
            @for (d of datos(); track $index; let i = $index) {
              <div
                class="barra-slot"
                role="listitem"
                tabindex="0"
                [attr.aria-label]="d.etiqueta + ': ' + d.texto"
                [class.activa]="activa() === i"
                (mouseenter)="activa.set(i)"
                (focus)="activa.set(i)"
                (blur)="activa.set(null)"
              >
                <span class="barra" [style.height.%]="altura(d.valor)"></span>
              </div>
            }
            @if (activa() !== null) {
              <div class="grafica-tooltip" role="status" [style.left.%]="posicionTooltip()">
                <strong>{{ datos()[activa()!].etiqueta }}</strong>
                <span>{{ datos()[activa()!].texto }}</span>
              </div>
            }
          </div>
          <div class="barras-ejes" aria-hidden="true">
            @for (d of datos(); track $index; let i = $index) {
              <span>{{ i % cadaCuanto() === 0 ? d.corta : '' }}</span>
            }
          </div>
        </div>
      }
    </figure>
  `,
})
export class GraficaBarras {
  readonly titulo = input.required<string>();
  readonly datos = input.required<DatoBarra[]>();
  // Encabezados de la vista de tabla
  readonly columna = input('Fecha');
  readonly medida = input('Valor');
  readonly formatoMaximo = input<(valor: number) => string>((v) => String(v));

  readonly verTabla = signal(false);
  readonly activa = signal<number | null>(null);

  private readonly maximo = computed(() => Math.max(0, ...this.datos().map((d) => d.valor)));
  readonly textoMaximo = computed(() => this.formatoMaximo()(this.maximo()));
  // Con muchas columnas (90 días) no caben todas las etiquetas: se muestra una de cada N
  readonly cadaCuanto = computed(() => Math.max(1, Math.ceil(this.datos().length / 12)));

  altura(valor: number): number {
    const max = this.maximo();
    return max > 0 ? (valor / max) * 100 : 0;
  }

  posicionTooltip(): number {
    const i = this.activa() ?? 0;
    const n = this.datos().length;
    // Centrado sobre la columna, sin salirse por los bordes
    return Math.min(85, Math.max(15, ((i + 0.5) / n) * 100));
  }
}

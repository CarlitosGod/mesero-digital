import { Component, OnInit, inject, signal } from '@angular/core';

import { GestionService } from '../../core/gestion.service';
import { StaffNav } from '../../core/staff-nav';
import { CartaGestion } from './carta-gestion';
import { EstadisticasGestion } from './estadisticas-gestion';
import { MesasGestion } from './mesas-gestion';

type Pestana = 'carta' | 'mesas' | 'estadisticas';

/**
 * Gestión del restaurante: carta, mesas y estadísticas.
 * El administrador puede cambiar todo; el resto del personal la ve en solo lectura
 * (los botones no aparecen y el backend rechaza los cambios con 403).
 */
@Component({
  selector: 'app-gestion',
  imports: [StaffNav, CartaGestion, MesasGestion, EstadisticasGestion],
  template: `
    <app-staff-nav />
    <main class="gestion">
      <div class="gestion-titulo">
        <h1>Gestión</h1>
        @if (perfilCargado() && !esAdministrador()) {
          <p class="solo-lectura">Solo lectura: los cambios los hace el administrador.</p>
        }
      </div>

      <div class="pestanas pestanas-gestion" role="tablist" aria-label="Secciones de gestión">
        @for (p of pestanas; track p.valor) {
          <button
            role="tab"
            [id]="'tab-' + p.valor"
            [attr.aria-selected]="pestana() === p.valor"
            [attr.aria-controls]="'panel-' + p.valor"
            [class.activa]="pestana() === p.valor"
            (click)="pestana.set(p.valor)"
          >
            {{ p.texto }}
          </button>
        }
      </div>

      <section role="tabpanel" [id]="'panel-' + pestana()" [attr.aria-labelledby]="'tab-' + pestana()">
        @switch (pestana()) {
          @case ('carta') { <app-carta-gestion [puedeEditar]="esAdministrador()" /> }
          @case ('mesas') { <app-mesas-gestion [puedeEditar]="esAdministrador()" /> }
          @case ('estadisticas') { <app-estadisticas-gestion /> }
        }
      </section>
    </main>
  `,
})
export class Gestion implements OnInit {
  private api = inject(GestionService);

  readonly pestanas: { valor: Pestana; texto: string }[] = [
    { valor: 'carta', texto: 'Carta' },
    { valor: 'mesas', texto: 'Mesas' },
    { valor: 'estadisticas', texto: 'Estadísticas' },
  ];
  readonly pestana = signal<Pestana>('carta');
  // Arranca en false: hasta saber quién es, no se muestra ningún botón de cambios
  readonly esAdministrador = signal(false);
  readonly perfilCargado = signal(false);

  ngOnInit(): void {
    this.api.yo().subscribe((perfil) => {
      this.esAdministrador.set(perfil.es_administrador);
      this.perfilCargado.set(true);
    });
  }
}

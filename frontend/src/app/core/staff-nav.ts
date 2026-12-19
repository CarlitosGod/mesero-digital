import { Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

import { AuthService } from './auth.service';

/** Barra superior compartida por las pantallas del personal. */
@Component({
  selector: 'app-staff-nav',
  imports: [RouterLink, RouterLinkActive],
  template: `
    <header class="staff-nav">
      <a class="marca" routerLink="/">Mesero Digital</a>
      <nav aria-label="Pantallas del personal">
        <a routerLink="/salon" routerLinkActive="activo" ariaCurrentWhenActive="page">Salón</a>
        <a routerLink="/cocina" routerLinkActive="activo" ariaCurrentWhenActive="page">Cocina</a>
        <a routerLink="/gestion" routerLinkActive="activo" ariaCurrentWhenActive="page">Gestión</a>
        <button class="btn-texto" (click)="auth.logout()">Salir</button>
      </nav>
    </header>
  `,
})
export class StaffNav {
  readonly auth = inject(AuthService);
}

import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth.service';

@Component({
  selector: 'app-login',
  imports: [FormsModule],
  template: `
    <main class="inicio">
      <form class="login" (ngSubmit)="entrar()">
        <h1>Entrada del personal</h1>
        <p class="suave">Usa el usuario que te dio el administrador.</p>
        <label>
          Usuario
          <input name="usuario" [(ngModel)]="usuario" autocomplete="username" required />
        </label>
        <label>
          Contraseña
          <input name="clave" type="password" [(ngModel)]="clave" autocomplete="current-password" required />
        </label>
        @if (error()) {
          <p class="error" role="alert">{{ error() }}</p>
        }
        <button class="btn btn-grande" [disabled]="cargando()">{{ cargando() ? 'Entrando…' : 'Entrar' }}</button>
      </form>
    </main>
  `,
})
export class Login {
  private auth = inject(AuthService);
  private router = inject(Router);

  usuario = '';
  clave = '';
  readonly cargando = signal(false);
  readonly error = signal<string | null>(null);

  entrar(): void {
    this.cargando.set(true);
    this.error.set(null);
    this.auth.login(this.usuario, this.clave).subscribe({
      next: () => this.router.navigate(['/salon']),
      error: () => {
        this.cargando.set(false);
        this.error.set('El usuario o la contraseña no coinciden. Revisa e intenta de nuevo.');
      },
    });
  }
}

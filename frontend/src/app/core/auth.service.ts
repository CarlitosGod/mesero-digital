import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';

import { API_URL } from './api.config';

const CLAVE_TOKEN = 'mesero_token';

/** Login del personal. Django devuelve un token que se guarda en localStorage. */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  readonly token = signal<string | null>(localStorage.getItem(CLAVE_TOKEN));
  readonly logueado = computed(() => this.token() !== null);

  login(username: string, password: string): Observable<{ token: string }> {
    return this.http.post<{ token: string }>(`${API_URL}/auth/login/`, { username, password }).pipe(
      tap(({ token }) => {
        localStorage.setItem(CLAVE_TOKEN, token);
        this.token.set(token);
      }),
    );
  }

  logout(): void {
    localStorage.removeItem(CLAVE_TOKEN);
    this.token.set(null);
    this.router.navigate(['/login']);
  }
}

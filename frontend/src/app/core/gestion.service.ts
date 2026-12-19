import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_URL } from './api.config';
import { CategoriaGestion, Estadisticas, MesaGestion, Perfil, PlatoBorrador, PlatoGestion } from './models';

/** Llamadas de la pantalla Gestión. El personal normal solo puede leer: el resto responde 403. */
@Injectable({ providedIn: 'root' })
export class GestionService {
  private http = inject(HttpClient);
  private base = `${API_URL}/gestion`;

  yo(): Observable<Perfil> {
    return this.http.get<Perfil>(`${API_URL}/auth/yo/`);
  }

  // ---- Carta ----
  categorias(): Observable<CategoriaGestion[]> {
    return this.http.get<CategoriaGestion[]>(`${this.base}/categorias/`);
  }

  crearCategoria(nombre: string, orden: number): Observable<CategoriaGestion> {
    return this.http.post<CategoriaGestion>(`${this.base}/categorias/`, { nombre, orden });
  }

  editarCategoria(id: number, cambios: Partial<Pick<CategoriaGestion, 'nombre' | 'orden'>>): Observable<CategoriaGestion> {
    return this.http.patch<CategoriaGestion>(`${this.base}/categorias/${id}/`, cambios);
  }

  borrarCategoria(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/categorias/${id}/`);
  }

  platos(): Observable<PlatoGestion[]> {
    return this.http.get<PlatoGestion[]>(`${this.base}/platos/`);
  }

  crearPlato(plato: PlatoBorrador): Observable<PlatoGestion> {
    return this.http.post<PlatoGestion>(`${this.base}/platos/`, plato);
  }

  editarPlato(id: number, cambios: Partial<PlatoBorrador>): Observable<PlatoGestion> {
    return this.http.patch<PlatoGestion>(`${this.base}/platos/${id}/`, cambios);
  }

  borrarPlato(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/platos/${id}/`);
  }

  // ---- Mesas ----
  mesas(): Observable<MesaGestion[]> {
    return this.http.get<MesaGestion[]>(`${this.base}/mesas/`);
  }

  crearMesa(numero: number, capacidad: number): Observable<MesaGestion> {
    return this.http.post<MesaGestion>(`${this.base}/mesas/`, { numero, capacidad });
  }

  cambiarMesa(id: number, activa: boolean): Observable<MesaGestion> {
    return this.http.patch<MesaGestion>(`${this.base}/mesas/${id}/`, { activa });
  }

  /** Solo se puede si la mesa nunca tuvo pedidos; si no, el servidor responde 400 y sugiere desactivarla. */
  borrarMesa(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/mesas/${id}/`);
  }

  qrUrl(token: string): string {
    return `${API_URL}/mesas/${token}/qr.svg`;
  }

  // ---- Estadísticas ----
  estadisticas(desde: string, hasta: string): Observable<Estadisticas> {
    return this.http.get<Estadisticas>(`${this.base}/estadisticas/`, { params: { desde, hasta } });
  }
}

/**
 * Convierte la respuesta de error de DRF en mensajes por campo, más uno general.
 * DRF manda {"precio": ["El precio debe ser mayor que 0."]} o {"detail": "..."}.
 */
export function erroresDelServidor(err: HttpErrorResponse): { campos: Record<string, string>; general: string | null } {
  const campos: Record<string, string> = {};
  let general: string | null = null;
  if (err.status === 403) return { campos, general: 'Solo el administrador puede hacer cambios en Gestión.' };
  if (err.status === 0) return { campos, general: 'No hay conexión con el servidor. Intenta de nuevo.' };
  const cuerpo = err.error;
  if (cuerpo && typeof cuerpo === 'object') {
    for (const [clave, valor] of Object.entries(cuerpo)) {
      const texto = Array.isArray(valor) ? String(valor[0]) : String(valor);
      if (clave === 'detail' || clave === 'non_field_errors') general = texto;
      else campos[clave] = texto;
    }
  }
  if (!general && Object.keys(campos).length === 0) general = 'No se pudo guardar. Intenta de nuevo.';
  return { campos, general };
}

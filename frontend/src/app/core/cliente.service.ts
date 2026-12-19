import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_URL } from './api.config';
import { Categoria, CuentaMesa, ItemCarrito, Llamado, Mesa, Pedido, TipoLlamado } from './models';

/**
 * Llamadas a la API que hace el cliente desde su mesa (no necesitan login).
 * Las de la cuenta llevan en X-Cuenta el código de la visita: si la mesa ya se cobró,
 * el servidor responde 409 "cuenta_cerrada" y no devuelve ningún pedido.
 */
@Injectable({ providedIn: 'root' })
export class ClienteService {
  private http = inject(HttpClient);

  private conCuenta(codigo: string): { headers: HttpHeaders } {
    return { headers: new HttpHeaders({ 'X-Cuenta': codigo }) };
  }

  menu(): Observable<Categoria[]> {
    return this.http.get<Categoria[]>(`${API_URL}/menu/`);
  }

  mesa(token: string): Observable<Mesa> {
    return this.http.get<Mesa>(`${API_URL}/mesas/${token}/`);
  }

  cuenta(token: string, codigo: string): Observable<CuentaMesa> {
    return this.http.get<CuentaMesa>(`${API_URL}/mesas/${token}/pedidos/`, this.conCuenta(codigo));
  }

  enviarPedido(token: string, codigo: string, items: ItemCarrito[], nota: string): Observable<Pedido> {
    const body = {
      nota,
      items: items.map((i) => ({ plato: i.plato.id, cantidad: i.cantidad, comentario: i.comentario })),
    };
    return this.http.post<Pedido>(`${API_URL}/mesas/${token}/pedidos/`, body, this.conCuenta(codigo));
  }

  cancelarPedido(token: string, codigo: string, id: number, motivo: string): Observable<Pedido> {
    return this.http.post<Pedido>(
      `${API_URL}/mesas/${token}/pedidos/${id}/cancelar/`,
      { motivo },
      this.conCuenta(codigo),
    );
  }

  llamar(token: string, codigo: string, tipo: TipoLlamado): Observable<Llamado> {
    return this.http.post<Llamado>(`${API_URL}/mesas/${token}/llamar/`, { tipo }, this.conCuenta(codigo));
  }
}

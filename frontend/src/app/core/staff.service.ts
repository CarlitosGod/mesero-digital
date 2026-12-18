import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_URL } from './api.config';
import { Llamado, MotivoCancelacion, Pedido, PlatoCocina, ResumenMesa } from './models';

/** Llamadas a la API para cocina, meseros y caja. El interceptor agrega el token. */
@Injectable({ providedIn: 'root' })
export class StaffService {
  private http = inject(HttpClient);
  private base = `${API_URL}/staff`;

  pedidosActivos(): Observable<Pedido[]> {
    return this.http.get<Pedido[]>(`${this.base}/pedidos/`, { params: { activos: 1 } });
  }

  /** Pedidos que cancelaron los clientes en los últimos minutos, para avisarle a la cocina. */
  canceladosPorCliente(): Observable<Pedido[]> {
    return this.http.get<Pedido[]>(`${this.base}/pedidos/`, { params: { cancelados_cliente: 1 } });
  }

  avanzarPedido(id: number): Observable<Pedido> {
    return this.http.post<Pedido>(`${this.base}/pedidos/${id}/avanzar/`, {});
  }

  cancelarPedido(id: number, motivo: MotivoCancelacion): Observable<Pedido> {
    return this.http.post<Pedido>(`${this.base}/pedidos/${id}/cancelar/`, { motivo });
  }

  platos(): Observable<PlatoCocina[]> {
    return this.http.get<PlatoCocina[]>(`${this.base}/platos/`);
  }

  cambiarDisponibilidad(id: number, disponible: boolean): Observable<PlatoCocina> {
    return this.http.patch<PlatoCocina>(`${this.base}/platos/${id}/`, { disponible });
  }

  llamados(): Observable<Llamado[]> {
    return this.http.get<Llamado[]>(`${this.base}/llamados/`);
  }

  atenderLlamado(id: number): Observable<Llamado> {
    return this.http.post<Llamado>(`${this.base}/llamados/${id}/atender/`, {});
  }

  mesas(): Observable<ResumenMesa[]> {
    return this.http.get<ResumenMesa[]>(`${this.base}/mesas/`);
  }

  cerrarMesa(id: number): Observable<{ pedidos_pagados: number }> {
    return this.http.post<{ pedidos_pagados: number }>(`${this.base}/mesas/${id}/cerrar/`, {});
  }

  qrUrl(token: string): string {
    return `${API_URL}/mesas/${token}/qr.svg`;
  }
}

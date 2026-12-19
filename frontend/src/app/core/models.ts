// Tipos que devuelve la API de Django. Los decimales llegan como string ("38000.00").

export interface Plato {
  id: number;
  nombre: string;
  descripcion: string;
  precio: string;
  imagen_url: string;
  tiempo_preparacion: number;
}

// Cómo ve la cocina un plato: incluye los agotados para poder volver a ofrecerlos
export interface PlatoCocina {
  id: number;
  nombre: string;
  categoria: string;
  disponible: boolean;
}

export interface Categoria {
  id: number;
  nombre: string;
  platos: Plato[];
}

export interface Mesa {
  id: number;
  numero: number;
  capacidad: number;
  token: string;
  cuenta_actual: string; // código de la visita actual; cambia cada vez que se cobra la mesa
}

export type EstadoPedido = 'recibido' | 'en_preparacion' | 'listo' | 'entregado' | 'cancelado';

// Motivos que elige la cocina. Deben coincidir con Pedido.MotivoCancelacion en el backend (models.py)
export type MotivoCancelacion =
  | 'sin_ingredientes'
  | 'cocina_saturada'
  | 'duplicado'
  | 'solicitud_cliente'
  | 'otro';

export type CanceladoPor = 'cliente' | 'cocina';

export interface ItemPedido {
  id: number;
  plato: number;
  plato_nombre: string;
  cantidad: number;
  precio_unitario: string;
  comentario: string;
  subtotal: string;
}

export interface Pedido {
  id: number;
  mesa_numero: number;
  estado: EstadoPedido;
  estado_display: string;
  nota: string;
  // Código de MotivoCancelacion si canceló la cocina; el texto que escribió si canceló el cliente
  motivo_cancelacion: string;
  motivo_cancelacion_display: string; // el texto que lee el cliente
  cancelado_por: CanceladoPor | '';
  pagado: boolean;
  creado: string;
  actualizado: string;
  items: ItemPedido[];
  total: string;
}

export interface CuentaMesa {
  pedidos: Pedido[];
  total: string;
  // Llamados de la mesa que el personal todavía no ha atendido
  llamados_pendientes: TipoLlamado[];
}

export type TipoLlamado = 'mesero' | 'cuenta';

export interface Llamado {
  id: number;
  mesa_numero: number;
  tipo: TipoLlamado;
  tipo_display: string;
  atendido: boolean;
  creado: string;
}

export interface ResumenMesa extends Mesa {
  pedidos_abiertos: number;
  total: string;
  llamados: TipoLlamado[];
}

// Lo que el cliente va armando antes de enviar el pedido
export interface ItemCarrito {
  plato: Plato;
  cantidad: number;
  comentario: string;
}

// ---------------------------------------------------------------------------
// Gestión (/api/gestion/)
// ---------------------------------------------------------------------------

export interface CategoriaGestion {
  id: number;
  nombre: string;
  orden: number;
  cantidad_platos: number;
}

export interface PlatoGestion {
  id: number;
  categoria: number;
  categoria_nombre: string;
  nombre: string;
  descripcion: string;
  precio: string;
  tiempo_preparacion: number;
  imagen_url: string;
  disponible: boolean;
  fue_pedido: boolean; // si ya se pidió no se puede borrar, solo marcar no disponible
}

// Lo que se manda al crear o editar un plato
export type PlatoBorrador = Omit<PlatoGestion, 'id' | 'categoria_nombre' | 'fue_pedido'>;

export interface MesaGestion {
  id: number;
  numero: number;
  capacidad: number;
  activa: boolean;
  token: string;
}

export interface Perfil {
  username: string;
  es_administrador: boolean;
}

export interface Estadisticas {
  desde: string; // AAAA-MM-DD
  hasta: string;
  resumen: { total: string; pedidos: number; ticket_promedio: string };
  por_dia: { fecha: string; pedidos: number; ingresos: string }[];
  por_dia_semana: { dia: string; pedidos: number }[];
  por_hora: { hora: number; pedidos: number }[];
  platos_mas_pedidos: { plato: number; nombre: string; cantidad: number; ingresos: string }[];
  cancelaciones: {
    cantidad: number;
    recientes: { id: number; mesa_numero: number; fecha: string; cancelado_por: CanceladoPor | ''; motivo: string }[];
  };
}

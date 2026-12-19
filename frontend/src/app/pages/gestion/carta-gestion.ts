import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { GestionService, erroresDelServidor } from '../../core/gestion.service';
import { CategoriaGestion, PlatoBorrador, PlatoGestion } from '../../core/models';

const BORRADOR_VACIO: PlatoBorrador = {
  categoria: 0,
  nombre: '',
  descripcion: '',
  precio: '',
  tiempo_preparacion: 15,
  imagen_url: '',
  disponible: true,
};

/** Pestaña Carta de Gestión: platos por categoría, su disponibilidad y el orden de las categorías. */
@Component({
  selector: 'app-carta-gestion',
  imports: [CurrencyPipe, FormsModule],
  templateUrl: './carta-gestion.html',
})
export class CartaGestion implements OnInit {
  private api = inject(GestionService);
  // Sin permiso de administrador no aparecen los botones de crear, editar ni borrar
  readonly puedeEditar = input(false);

  readonly categorias = signal<CategoriaGestion[]>([]);
  readonly platos = signal<PlatoGestion[]>([]);
  readonly cargado = signal(false);
  readonly aviso = signal<string | null>(null);
  readonly guardandoDisponible = signal<number | null>(null);

  // ---- Formulario del plato ----
  readonly formAbierto = signal(false);
  readonly editando = signal<PlatoGestion | null>(null); // null = plato nuevo
  borrador: PlatoBorrador = { ...BORRADOR_VACIO };
  readonly errores = signal<Record<string, string>>({});
  readonly errorGeneral = signal<string | null>(null);
  readonly guardando = signal(false);
  readonly confirmandoBorrar = signal(false);

  // ---- Categorías ----
  nuevaCategoria = '';
  readonly errorCategoria = signal<string | null>(null);
  readonly renombrando = signal<number | null>(null);
  nombreCategoria = '';

  readonly categoriasOrdenadas = computed(() =>
    [...this.categorias()].sort((a, b) => a.orden - b.orden || a.nombre.localeCompare(b.nombre)),
  );

  // [[categoría, sus platos], ...] en el orden de la carta
  readonly grupos = computed(() =>
    this.categoriasOrdenadas().map((c) => ({
      categoria: c,
      platos: this.platos()
        .filter((p) => p.categoria === c.id)
        .sort((a, b) => a.nombre.localeCompare(b.nombre)),
    })),
  );

  ngOnInit(): void {
    this.recargar();
  }

  private recargar(): void {
    this.api.categorias().subscribe((c) => this.categorias.set(c));
    this.api.platos().subscribe((p) => {
      this.platos.set(p);
      this.cargado.set(true);
    });
  }

  private mostrarAviso(texto: string): void {
    this.aviso.set(texto);
    setTimeout(() => this.aviso.set(null), 4000);
  }

  // ---------------- Disponibilidad ----------------

  alternarDisponible(plato: PlatoGestion): void {
    if (!this.puedeEditar() || this.guardandoDisponible() === plato.id) return;
    const disponible = !plato.disponible;
    this.guardandoDisponible.set(plato.id);
    // Se cambia de una vez en pantalla; si el servidor no acepta, vuelve atrás
    this.reemplazarPlato({ ...plato, disponible });
    this.api.editarPlato(plato.id, { disponible }).subscribe({
      next: (p) => {
        this.guardandoDisponible.set(null);
        this.reemplazarPlato(p);
      },
      error: (err: HttpErrorResponse) => {
        this.guardandoDisponible.set(null);
        this.reemplazarPlato(plato);
        this.mostrarAviso(erroresDelServidor(err).general ?? 'No se pudo cambiar la disponibilidad.');
      },
    });
  }

  private reemplazarPlato(nuevo: PlatoGestion): void {
    this.platos.update((l) => l.map((p) => (p.id === nuevo.id ? nuevo : p)));
  }

  // ---------------- Formulario del plato ----------------

  abrirNuevo(categoria?: CategoriaGestion): void {
    this.editando.set(null);
    this.borrador = { ...BORRADOR_VACIO, categoria: categoria?.id ?? this.categoriasOrdenadas()[0]?.id ?? 0 };
    this.prepararFormulario();
  }

  abrirEdicion(plato: PlatoGestion): void {
    this.editando.set(plato);
    const { id: _id, categoria_nombre: _cn, fue_pedido: _fp, ...datos } = plato;
    this.borrador = { ...datos, precio: String(Math.round(Number(plato.precio))) };
    this.prepararFormulario();
  }

  private prepararFormulario(): void {
    this.errores.set({});
    this.errorGeneral.set(null);
    this.confirmandoBorrar.set(false);
    this.formAbierto.set(true);
  }

  cerrarFormulario(): void {
    this.formAbierto.set(false);
  }

  /** Las mismas reglas del backend, para avisar antes de enviar. El backend vuelve a validar. */
  private validar(): Record<string, string> {
    const b = this.borrador;
    const e: Record<string, string> = {};
    if (!b.nombre.trim()) e['nombre'] = 'Escribe el nombre del plato.';
    if (!b.categoria) e['categoria'] = 'Elige una categoría.';
    const precio = Number(b.precio);
    if (String(b.precio).trim() === '' || Number.isNaN(precio)) e['precio'] = 'Escribe el precio.';
    else if (precio <= 0) e['precio'] = 'El precio debe ser mayor que 0.';
    const minutos = Number(b.tiempo_preparacion);
    if (!Number.isInteger(minutos) || minutos < 1 || minutos > 180) {
      e['tiempo_preparacion'] = 'El tiempo de preparación debe estar entre 1 y 180 minutos.';
    }
    return e;
  }

  guardar(): void {
    const errores = this.validar();
    this.errores.set(errores);
    this.errorGeneral.set(null);
    if (Object.keys(errores).length > 0 || this.guardando()) return;

    const datos: PlatoBorrador = {
      ...this.borrador,
      nombre: this.borrador.nombre.trim(),
      descripcion: this.borrador.descripcion.trim(),
      imagen_url: this.borrador.imagen_url.trim(),
      precio: String(this.borrador.precio),
      tiempo_preparacion: Number(this.borrador.tiempo_preparacion),
    };
    const editando = this.editando();
    const peticion = editando ? this.api.editarPlato(editando.id, datos) : this.api.crearPlato(datos);
    this.guardando.set(true);
    peticion.subscribe({
      next: (plato) => {
        this.guardando.set(false);
        this.formAbierto.set(false);
        if (editando) this.reemplazarPlato(plato);
        else this.platos.update((l) => [...l, plato]);
        this.contarPlatos();
        this.mostrarAviso(editando ? `Guardaste ${plato.nombre}` : `Agregaste ${plato.nombre} a la carta`);
      },
      error: (err: HttpErrorResponse) => this.mostrarErrores(err),
    });
  }

  borrar(): void {
    const plato = this.editando();
    if (!plato) return;
    this.guardando.set(true);
    this.api.borrarPlato(plato.id).subscribe({
      next: () => {
        this.guardando.set(false);
        this.formAbierto.set(false);
        this.platos.update((l) => l.filter((p) => p.id !== plato.id));
        this.contarPlatos();
        this.mostrarAviso(`Borraste ${plato.nombre}`);
      },
      error: (err: HttpErrorResponse) => {
        this.confirmandoBorrar.set(false);
        this.mostrarErrores(err);
      },
    });
  }

  private mostrarErrores(err: HttpErrorResponse): void {
    this.guardando.set(false);
    const { campos, general } = erroresDelServidor(err);
    this.errores.set(campos);
    this.errorGeneral.set(general);
  }

  // El contador de platos de cada categoría decide si se puede borrar
  private contarPlatos(): void {
    const cuenta = new Map<number, number>();
    for (const p of this.platos()) cuenta.set(p.categoria, (cuenta.get(p.categoria) ?? 0) + 1);
    this.categorias.update((cs) => cs.map((c) => ({ ...c, cantidad_platos: cuenta.get(c.id) ?? 0 })));
  }

  // ---------------- Categorías ----------------

  crearCategoria(): void {
    const nombre = this.nuevaCategoria.trim();
    if (!nombre) {
      this.errorCategoria.set('Escribe el nombre de la categoría.');
      return;
    }
    const orden = Math.max(0, ...this.categorias().map((c) => c.orden)) + 1;
    this.api.crearCategoria(nombre, orden).subscribe({
      next: (c) => {
        this.categorias.update((l) => [...l, c]);
        this.nuevaCategoria = '';
        this.errorCategoria.set(null);
      },
      error: (err: HttpErrorResponse) => this.errorCategoria.set(this.primerError(err)),
    });
  }

  empezarRenombrar(c: CategoriaGestion): void {
    this.renombrando.set(c.id);
    this.nombreCategoria = c.nombre;
    this.errorCategoria.set(null);
  }

  guardarNombre(c: CategoriaGestion): void {
    const nombre = this.nombreCategoria.trim();
    if (!nombre) {
      this.errorCategoria.set('Escribe el nombre de la categoría.');
      return;
    }
    this.api.editarCategoria(c.id, { nombre }).subscribe({
      next: (nueva) => {
        this.renombrando.set(null);
        this.categorias.update((l) => l.map((x) => (x.id === c.id ? { ...x, nombre: nueva.nombre } : x)));
        this.platos.update((l) => l.map((p) => (p.categoria === c.id ? { ...p, categoria_nombre: nueva.nombre } : p)));
      },
      error: (err: HttpErrorResponse) => this.errorCategoria.set(this.primerError(err)),
    });
  }

  /** Sube o baja una categoría en la carta. Se renumeran todas (1, 2, 3...) y se guardan las que cambiaron. */
  mover(c: CategoriaGestion, paso: -1 | 1): void {
    const lista = [...this.categoriasOrdenadas()];
    const i = lista.findIndex((x) => x.id === c.id);
    const j = i + paso;
    if (j < 0 || j >= lista.length) return;
    [lista[i], lista[j]] = [lista[j], lista[i]];
    const cambios = lista.map((x, k) => ({ ...x, orden: k + 1 })).filter((x) => x.orden !== this.ordenDe(x.id));
    const antes = this.categorias();
    this.categorias.set(lista.map((x, k) => ({ ...x, orden: k + 1 })));
    for (const x of cambios) {
      this.api.editarCategoria(x.id, { orden: x.orden }).subscribe({
        error: (err: HttpErrorResponse) => {
          this.categorias.set(antes);
          this.errorCategoria.set(this.primerError(err));
        },
      });
    }
  }

  private ordenDe(id: number): number | undefined {
    return this.categorias().find((c) => c.id === id)?.orden;
  }

  borrarCategoria(c: CategoriaGestion): void {
    this.api.borrarCategoria(c.id).subscribe({
      next: () => this.categorias.update((l) => l.filter((x) => x.id !== c.id)),
      error: (err: HttpErrorResponse) => this.errorCategoria.set(this.primerError(err)),
    });
  }

  private primerError(err: HttpErrorResponse): string {
    const { campos, general } = erroresDelServidor(err);
    return general ?? Object.values(campos)[0] ?? 'No se pudo guardar la categoría.';
  }
}

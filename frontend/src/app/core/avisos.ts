import { Component, WritableSignal, input, signal } from '@angular/core';

/** Color del aviso: llamado de una mesa, pedido listo o pedido cancelado. */
export type TonoAviso = 'llamado' | 'listo' | 'cancelado';

export interface AvisoPersonal {
  id: number;
  tono: TonoAviso;
  texto: string;
  lineas?: string[]; // por ejemplo, los platos de un pedido listo
}

// Lo que dura un aviso en pantalla si nadie lo cierra
const DURACION_MS = 8000;

/**
 * Avisos de la cocina y el salón: una pila de mensajes que se van solos, más el "ding"
 * con su botón de encender/apagar guardado en localStorage (cada pantalla con su clave).
 * El sonido arranca apagado: el navegador no deja sonar nada hasta que hay un clic.
 */
export class AvisosPersonal {
  readonly lista = signal<AvisoPersonal[]>([]);
  readonly sonido: WritableSignal<boolean>;
  private siguienteId = 1;
  private audio: AudioContext | null = null;

  constructor(private readonly claveSonido: string) {
    this.sonido = signal(localStorage.getItem(claveSonido) === '1');
  }

  mostrar(aviso: Omit<AvisoPersonal, 'id'>): void {
    const id = this.siguienteId++;
    this.lista.update((l) => [...l, { ...aviso, id }]);
    setTimeout(() => this.cerrar(id), DURACION_MS);
  }

  cerrar(id: number): void {
    this.lista.update((l) => l.filter((a) => a.id !== id));
  }

  alternarSonido(): void {
    const activo = !this.sonido();
    this.sonido.set(activo);
    localStorage.setItem(this.claveSonido, activo ? '1' : '0');
    // El clic sirve de permiso para el audio; se suena una vez para que se sepa cómo es
    if (activo) this.ding(true);
  }

  /** "Ding" corto armado con Web Audio: un tono que se apaga solo, sin archivos de sonido. */
  ding(aunqueEsteApagado = false): void {
    if (!this.sonido() && !aunqueEsteApagado) return;
    try {
      this.audio ??= new AudioContext();
      const ctx = this.audio;
      if (ctx.state === 'suspended') void ctx.resume();
      const t = ctx.currentTime;
      const tono = ctx.createOscillator();
      const volumen = ctx.createGain();
      tono.type = 'sine';
      tono.frequency.setValueAtTime(1320, t);
      tono.frequency.exponentialRampToValueAtTime(880, t + 0.25);
      volumen.gain.setValueAtTime(0.0001, t);
      volumen.gain.exponentialRampToValueAtTime(0.35, t + 0.01);
      volumen.gain.exponentialRampToValueAtTime(0.0001, t + 0.6);
      tono.connect(volumen).connect(ctx.destination);
      tono.start(t);
      tono.stop(t + 0.65);
    } catch {
      // Sin Web Audio la pantalla sigue funcionando, solo que en silencio
    }
  }
}

/**
 * Devuelve los elementos que no estaban en la consulta anterior. En la primera consulta
 * (conocidos === null) no devuelve nada: lo que ya había al abrir la pantalla no es "nuevo".
 */
export function nuevosDesde<T extends { id: number }>(conocidos: ReadonlySet<number> | null, actuales: T[]): T[] {
  return conocidos ? actuales.filter((x) => !conocidos.has(x.id)) : [];
}

/** Pila de avisos en la esquina de la pantalla. */
@Component({
  selector: 'app-avisos-personal',
  template: `
    <div class="avisos-personal" role="status" aria-live="polite">
      @for (aviso of avisos().lista(); track aviso.id) {
        <div
          class="aviso-personal"
          [attr.data-tono]="aviso.tono"
          animate.enter="aviso-entrada"
          animate.leave="fundido-salida"
        >
          <div>
            <p class="aviso-texto">{{ aviso.texto }}</p>
            @if (aviso.lineas?.length) {
              <ul>
                @for (linea of aviso.lineas; track $index) {
                  <li>{{ linea }}</li>
                }
              </ul>
            }
          </div>
          <button class="btn-texto" (click)="avisos().cerrar(aviso.id)" aria-label="Cerrar aviso">✕</button>
        </div>
      }
    </div>
  `,
})
export class AvisosPila {
  readonly avisos = input.required<AvisosPersonal>();
}

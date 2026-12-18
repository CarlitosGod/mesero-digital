/** true si la persona pidió "reducir movimiento" en su sistema: en ese caso no se anima nada desde TypeScript. */
export function reducirMovimiento(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Cambia la pantalla dentro de una View Transition si el navegador la soporta.
 * Sin soporte (o con "reducir movimiento") solo aplica el cambio, como si no hubiera animación.
 * `cambiar` debe dejar el DOM ya actualizado al terminar (por ejemplo con detectChanges()).
 */
export function conTransicion(cambiar: () => void, antes?: () => void, despues?: () => void): void {
  if (!document.startViewTransition || reducirMovimiento()) {
    cambiar();
    return;
  }
  antes?.();
  const transicion = document.startViewTransition(cambiar);
  transicion.finished.finally(() => despues?.());
}

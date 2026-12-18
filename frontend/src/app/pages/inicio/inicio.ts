import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-inicio',
  imports: [RouterLink],
  template: `
    <div class="portada">
    <main class="inicio">
      <div class="marcador" aria-hidden="true"><span>Mesa</span><strong>1</strong></div>
      <h1>Mesero Digital</h1>
      <p>
        Cada mesa tiene un código QR. El cliente lo escanea, ve la carta y pide desde su celular.
        Los pedidos llegan a la cocina y los avisos al salón.
      </p>
      <div class="inicio-acciones">
        <a class="btn btn-grande" routerLink="/salon">Entrar al salón</a>
        <a class="btn-claro btn-grande" routerLink="/cocina">Entrar a la cocina</a>
      </div>
    </main>
    </div>
  `,
})
export class Inicio {}

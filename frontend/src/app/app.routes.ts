import { Routes } from '@angular/router';

import { authGuard } from './core/auth.guard';

// loadComponent hace lazy loading: cada página se descarga solo cuando se visita.
export const routes: Routes = [
  { path: '', loadComponent: () => import('./pages/inicio/inicio').then((m) => m.Inicio) },
  { path: 'mesa/:token', loadComponent: () => import('./pages/mesa/mesa').then((m) => m.MesaPage) },
  { path: 'login', loadComponent: () => import('./pages/login/login').then((m) => m.Login) },
  {
    path: 'cocina',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/cocina/cocina').then((m) => m.Cocina),
  },
  {
    path: 'salon',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/salon/salon').then((m) => m.Salon),
  },
  {
    // Todo el personal entra; quien no es administrador la ve en solo lectura
    path: 'gestion',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/gestion/gestion').then((m) => m.Gestion),
  },
  { path: '**', redirectTo: '' },
];

import { Component, input } from '@angular/core';
import { dishPhoto } from '../core/dish';

@Component({
  selector: 'app-dish-art',
  template: `<img [src]="src()" [alt]="label()" />`,
  styles: `
    :host { display: block; width: 100%; height: 100%; }
    img { width: 100%; height: 100%; object-fit: cover; }
  `,
})
export class DishArtComponent {
  readonly kind = input('blanc');
  readonly label = input('Plat OkokTinent');
  readonly imageUrl = input('');

  src(): string {
    return dishPhoto(`${this.kind()} ${this.label()}`, this.imageUrl());
  }
}

import { Component, inject, input, output, signal } from '@angular/core';
import { ApiFacade } from '../core/api.facade';
import { DISH_PHOTOS, dishPhoto } from '../core/dish';
import { detailOf } from '../core/errors';
import { ToastService } from '../core/toast.service';
import { IconComponent } from './icon.component';

@Component({
  selector: 'app-photo-pick',
  imports: [IconComponent],
  template: `
    <div class="photo-pick">
      <p class="photo-pick-label">{{ label() }}</p>
      <div class="photo-pick-preview">
        <img [src]="preview()" [alt]="label()" />
        <div>
          <strong>{{ current() ? 'Photo choisie' : 'Photo par défaut' }}</strong>
          <p class="tiny">Choisissez une photo de la cuisine, ou ajoutez un fichier.</p>
        </div>
      </div>
      <div class="photo-pick-grid" role="listbox" [attr.aria-label]="label()">
        @for (photo of photos; track photo.src) {
          <button
            type="button"
            class="photo-pick-item"
            [class.on]="current() === photo.src"
            [attr.aria-label]="photo.label"
            (click)="choose(photo.src)"
          >
            <img [src]="photo.src" [alt]="photo.label" />
          </button>
        }
      </div>
      <div class="row wrap">
        <label class="btn-ghost photo-pick-file">
          <app-icon name="image" [size]="16" />
          Ajouter un fichier
          <input type="file" accept="image/jpeg,image/png,image/webp" (change)="onFile($event)" />
        </label>
      </div>
    </div>
  `,
})
export class PhotoPickComponent {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly label = input('Photo du plat');
  readonly value = input('');
  readonly fallback = input('okok');
  readonly valueChange = output<string>();
  readonly photos = DISH_PHOTOS;
  readonly busy = signal(false);

  current(): string {
    return this.value();
  }

  preview(): string {
    return dishPhoto(this.fallback(), this.value());
  }

  choose(src: string): void {
    this.valueChange.emit(src);
  }

  async onFile(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file || this.busy()) return;
    this.busy.set(true);
    try {
      this.valueChange.emit(await this.api.televerserPhoto(file));
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}

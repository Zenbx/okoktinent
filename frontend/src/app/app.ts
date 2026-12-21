import { Component, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { ToastService } from './core/toast.service';
import { DemoBarComponent } from './shared/demo-bar.component';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, DemoBarComponent],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  readonly toast = inject(ToastService);
}

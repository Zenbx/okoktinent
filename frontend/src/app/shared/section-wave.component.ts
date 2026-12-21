import { AfterViewInit, Component, ElementRef, HostListener, inject, input, signal } from '@angular/core';

let waveSeq = 0;

@Component({
  selector: 'app-section-wave',
  template: `
    <svg [attr.viewBox]="'0 0 ' + width() + ' ' + height()" preserveAspectRatio="none" aria-hidden="true">
      <path [attr.fill]="fill()" [attr.d]="fillPath()" />
      @if (withText()) {
        <defs>
          <path [attr.id]="pathId" [attr.d]="textPath()" />
        </defs>
        <text class="wave-ticker-text" [attr.fill]="ink()">
          <textPath [attr.href]="'#' + pathId">
            @if (motion()) {
              <animate attributeName="startOffset" from="0%" to="-50%" dur="32s" repeatCount="indefinite" />
            }
            {{ ticker }}
          </textPath>
        </text>
      }
    </svg>
  `,
  styles: `
    :host {
      position: absolute;
      left: 0;
      right: 0;
      bottom: -1px;
      display: block;
      width: 100%;
      height: 120px;
      pointer-events: none;
    }
    svg { display: block; width: 100%; height: 100%; }
    .wave-ticker-text {
      font-family: Anton, sans-serif;
      font-size: 16px;
      font-weight: 400;
      letter-spacing: 0.08em;
    }
    @media (max-width: 900px) {
      :host { height: 88px; }
      .wave-ticker-text { font-size: 13px; letter-spacing: 0.06em; }
    }
  `,
})
export class SectionWaveComponent implements AfterViewInit {
  readonly fill = input('#d8e5d6');
  readonly ink = input('#00473c');
  readonly withText = input(false);
  readonly pathId = `okok-wave-${++waveSeq}`;
  readonly ticker = 'OKOK DU CAMPUS  •  MARDI ET JEUDI  •  12H–14H  •  ENSPY YAOUNDÉ  •  SANS COMPTE  •  MELEN  •  MVAN  •  NGOA-EKELLE  •  MOMO  •  ORANGE MONEY  •  '.repeat(4);
  readonly width = signal(1200);
  readonly height = signal(120);
  readonly motion = signal(true);
  private readonly host = inject(ElementRef<HTMLElement>);

  ngAfterViewInit(): void {
    this.motion.set(!window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    this.measure();
  }

  @HostListener('window:resize')
  measure(): void {
    const box = this.host.nativeElement.getBoundingClientRect();
    if (box.width > 0) this.width.set(Math.round(box.width));
    if (box.height > 0) this.height.set(Math.round(box.height));
  }

  fillPath(): string {
    return `${this.curve(0)} L${this.width()},${this.height()} L0,${this.height()} Z`;
  }

  textPath(): string {
    return this.curve(22);
  }

  private curve(shift: number): string {
    const w = this.width();
    const h = this.height();
    const x = (n: number) => ((n / 1440) * w).toFixed(1);
    const y = (n: number) => ((n / 120) * h + shift).toFixed(1);
    return `M0,${y(86)} C${x(180)},${y(82)} ${x(300)},${y(30)} ${x(560)},${y(26)} C${x(820)},${y(22)} ${x(980)},${y(90)} ${x(1160)},${y(94)} C${x(1280)},${y(96)} ${x(1370)},${y(72)} ${x(1440)},${y(64)}`;
  }
}

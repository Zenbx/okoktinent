import { AfterViewInit, Directive, ElementRef, OnDestroy, inject, output } from '@angular/core';

@Directive({
  selector: '[appInView]',
  standalone: true,
})
export class InViewDirective implements AfterViewInit, OnDestroy {
  readonly appInView = output<void>();
  private readonly el = inject(ElementRef<HTMLElement>);
  private observer?: IntersectionObserver;
  private done = false;
  private readonly onScroll = () => this.check();

  ngAfterViewInit(): void {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      this.reveal();
      return;
    }
    this.observer = new IntersectionObserver(() => this.check(), { threshold: [0, 0.12, 0.28] });
    this.observer.observe(this.el.nativeElement);
    window.addEventListener('scroll', this.onScroll, { passive: true });
    this.check();
  }

  ngOnDestroy(): void {
    this.teardown();
  }

  private check(): void {
    if (this.done) return;
    const rect = this.el.nativeElement.getBoundingClientRect();
    const view = window.innerHeight;
    const visible = rect.top < view * 0.92 && rect.bottom > view * 0.06;
    const passed = rect.bottom <= 0;
    if (visible || passed) this.reveal();
  }

  private reveal(): void {
    if (this.done) return;
    this.done = true;
    this.appInView.emit();
    this.teardown();
  }

  private teardown(): void {
    this.observer?.disconnect();
    window.removeEventListener('scroll', this.onScroll);
  }
}

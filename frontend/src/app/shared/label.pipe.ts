import { Pipe, PipeTransform } from '@angular/core';
import { labelOf } from '../core/labels';

@Pipe({ name: 'label' })
export class LabelPipe implements PipeTransform {
  transform(value: string | null | undefined): string {
    return labelOf(value);
  }
}

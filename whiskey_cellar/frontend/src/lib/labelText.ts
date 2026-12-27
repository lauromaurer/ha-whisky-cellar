/** What is printed on a plain label while there is no photo. */
export interface LabelText {
  /** Small line on top, e.g. the distillery. */
  top: string;
  main: string;
}

/** Dark ink on light paper, light ink on dark paper. */
export function inkOn(paper: string): string {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(paper.slice(at, at + 2), 16));
  return r * 0.3 + g * 0.59 + b * 0.11 > 120 ? "#33251a" : "#f0e4cc";
}

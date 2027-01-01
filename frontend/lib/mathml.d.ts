import type { HTMLAttributes } from "react";

// Los navegadores dibujan MathML, pero los tipos de React no lo traen.
type Tag = HTMLAttributes<MathMLElement> & { display?: "block" | "inline"; width?: string };
type Names = "math" | "mi" | "mn" | "mo" | "mrow" | "mtext" | "mspace" | "msub" | "msup" | "msubsup" | "munder" | "mover" | "mfrac" | "msqrt";

declare module "react" {
  namespace JSX {
    interface IntrinsicElements extends Record<Names, Tag> {}
  }
}

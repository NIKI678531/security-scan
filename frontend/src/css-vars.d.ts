// ADR-0012: the only inline style allowed is a CSS custom property consumed by a class.
import "react";

declare module "react" {
  interface CSSProperties {
    [property: `--${string}`]: string | number | undefined;
  }
}

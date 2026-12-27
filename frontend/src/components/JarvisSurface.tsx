/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import type { CSSProperties, ReactNode } from 'react';

export type JarvisAppearance = {
  compact: boolean;
  custom: boolean;
  motion: boolean;
  variables: Record<string, string>;
};

/** React owns every root class, so speech-phase updates cannot erase widget mode. */
export function JarvisSurface({ className, style, appearance, children }: {
  className: string; style?: CSSProperties; appearance?: JarvisAppearance; children: ReactNode;
}) {
  const classes = [className, appearance?.compact ? 'jw-compact' : '', appearance?.custom ? 'jw-custom' : '', appearance?.motion === false ? 'jw-reduced' : ''].filter(Boolean).join(' ');
  return <div className={classes} style={{ ...style, ...appearance?.variables }}>{children}</div>;
}

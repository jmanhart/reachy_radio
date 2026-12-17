// Transport + star glyphs. manhart-ui has none of these yet; same IconProps shape as its icons.
import type { IconProps } from "manhart-ui";

function Svg({ size = "1em", "aria-hidden": ariaHidden = true, children, ...props }: IconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="currentColor"
      aria-hidden={ariaHidden}
      {...props}
    >
      {children}
    </svg>
  );
}

export const PlayIcon = (props: IconProps) => (
  <Svg {...props}>
    <path d="M7 4.5v15a1 1 0 0 0 1.5.86l12.5-7.5a1 1 0 0 0 0-1.72L8.5 3.64A1 1 0 0 0 7 4.5Z" />
  </Svg>
);

export const PauseIcon = (props: IconProps) => (
  <Svg {...props}>
    <rect x="5" y="4" width="5" height="16" rx="1.5" />
    <rect x="14" y="4" width="5" height="16" rx="1.5" />
  </Svg>
);

export const StopIcon = (props: IconProps) => (
  <Svg {...props}>
    <rect x="5" y="5" width="14" height="14" rx="2" />
  </Svg>
);

export const StarIcon = ({ filled = false, ...props }: IconProps & { filled?: boolean }) => (
  <Svg {...props} fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth={1.8}>
    <path
      strokeLinejoin="round"
      d="m12 3.5 2.6 5.3 5.9.86-4.25 4.14 1 5.85L12 16.9l-5.25 2.75 1-5.85L3.5 9.66l5.9-.86L12 3.5Z"
    />
  </Svg>
);

export const VolumeLowIcon = (props: IconProps) => (
  <Svg {...props}>
    <path d="M4 9.5v5a1 1 0 0 0 1 1h3l4.4 3.7a.9.9 0 0 0 1.6-.7V5.5a.9.9 0 0 0-1.6-.7L8 8.5H5a1 1 0 0 0-1 1Z" />
    <path d="M16.5 9a4 4 0 0 1 0 6" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" />
  </Svg>
);

export const VolumeHighIcon = (props: IconProps) => (
  <Svg {...props}>
    <path d="M2 9.5v5a1 1 0 0 0 1 1h3l4.4 3.7a.9.9 0 0 0 1.6-.7V5.5a.9.9 0 0 0-1.6-.7L6 8.5H3a1 1 0 0 0-1 1Z" />
    <path
      d="M14.5 9a4 4 0 0 1 0 6M17.5 6a8 8 0 0 1 0 12"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
    />
  </Svg>
);

export const PowerIcon = (props: IconProps) => (
  <Svg {...props} fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round">
    <path d="M12 3.5v8" />
    <path d="M7.05 6.4a7.5 7.5 0 1 0 9.9 0" />
  </Svg>
);

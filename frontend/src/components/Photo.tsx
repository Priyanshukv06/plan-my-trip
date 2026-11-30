import { photoCredit, type Photo } from "../api/photos";
import { useImageReady } from "../hooks/usePhotos";

/**
 * A photo filling its (positioned) parent: fades in once decoded, optionally drifts slowly,
 * with an overlay on top for legible text. Decorative, so it's hidden from screen readers.
 */
export function PhotoBackdrop({
  photo,
  overlay,
  drift = false,
  className = "",
}: {
  photo: Photo | null | undefined;
  overlay?: string;
  drift?: boolean;
  className?: string;
}) {
  const ready = useImageReady(photo?.url);
  if (!photo) return null;
  return (
    <div aria-hidden className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}>
      <img
        src={photo.url}
        alt=""
        decoding="async"
        loading="lazy"
        referrerPolicy="no-referrer"
        className={`size-full object-cover transition-opacity duration-1000 ${ready ? "opacity-100" : "opacity-0"} ${drift ? "photo-drift" : ""}`}
      />
      {overlay && <div className="absolute inset-0" style={{ background: overlay }} />}
    </div>
  );
}

/** Author and licence, linking to the file's Commons page (required by CC licences). */
export function PhotoCredit({ photo, className = "" }: { photo: Photo | null | undefined; className?: string }) {
  if (!photo) return null;
  const text = photoCredit(photo);
  return photo.file_url ? (
    <a href={photo.file_url} target="_blank" rel="noreferrer" className={`hover:underline ${className}`} title={text}>
      {text}
    </a>
  ) : (
    <span className={className}>{text}</span>
  );
}

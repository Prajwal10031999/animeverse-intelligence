import { useState } from "react";

/** Poster/cover image from a provider CDN. If there is no image or it fails to load, a typographic spine is
 *  drawn instead — never a stock or guessed image. */
export function Cover({
  src,
  title,
  size = "md",
  label,
}: {
  src: string | null | undefined;
  title: string;
  size?: "sm" | "md" | "lg";
  label?: string;
}) {
  const [failed, setFailed] = useState(false);
  const show = !!src && !failed;
  return (
    <div className={`cover cover--${size}${show ? "" : " cover--empty"}`}>
      {show ? (
        <img src={src!} alt={`Cover of ${title}`} loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
      ) : (
        <div className="cover__spine" role="img" aria-label={`${title} (no cover image available)`}>
          <span className="cover__title">{title}</span>
          {label && <span className="cover__label">{label}</span>}
        </div>
      )}
    </div>
  );
}

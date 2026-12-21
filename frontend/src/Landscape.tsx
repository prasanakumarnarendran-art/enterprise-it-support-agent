// Layered alpine landscape with deterministic ridgelines and conifers.
export default function Landscape() {
  const rand = (i: number) => Math.abs(Math.sin(i * 43.11) * 18317) % 1;
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 700 640"
      preserveAspectRatio="xMidYMax slice"
      className="scene"
    >
      <defs>
        <linearGradient id="sky" x2="0" y2="1">
          <stop stopColor="#104740" />
          <stop offset=".52" stopColor="#78ad93" />
          <stop offset=".8" stopColor="#ffd796" />
        </linearGradient>
        <linearGradient id="sun" x2="0" y2="1">
          <stop stopColor="#ffedb7" />
          <stop offset="1" stopColor="#ffb665" />
        </linearGradient>
        <path
          id="pine"
          d="M0 0L-6 20 -3 19 -10 33 -5 31 -14 49 -7 46 -18 64 -9 61 -20 79 -2 73 -2 90 2 90 2 73 20 79 9 61 18 64 7 46 14 49 5 31 10 33 3 19 6 20Z"
        />
        <filter id="paper">
          <feTurbulence
            type="fractalNoise"
            baseFrequency=".68"
            numOctaves="3"
            stitchTiles="stitch"
          />
        </filter>
      </defs>
      <rect width="700" height="640" fill="url(#sky)" />
      {Array.from({ length: 57 }, (_, i) => (
        <circle
          key={i}
          cx={rand(i) * 700}
          cy={rand(i + 67) * 230}
          r={rand(i + 8) * 1.3}
          fill="#fff1c3"
          opacity=".65"
        />
      ))}
      <circle cx="468" cy="299" r="103" fill="url(#sun)" />
      <path
        fill="#f9eac1"
        opacity=".46"
        d="M337 274h195l-98 6zm138 30h184l-103-6zm-448 4h249l-142-7z"
      />
      <path
        fill="#85a88b"
        d="M0 360L86 291 145 331 265 249 319 293 333 287 406 346 487 320 594 260 700 298V640H0Z"
      />
      <path
        fill="#c0cb9f"
        d="M265 249l54 44 14-6 73 59-87-36-32-29 5 22-35-27-39 16zM594 260l-15 28-43 5z"
      />
      <path
        fill="#508c79"
        d="M0 270L93 324 122 318 220 377 309 352 455 396 567 332 700 283V640H0Z"
      />
      <path
        fill="#27675d"
        d="M0 323Q130 342 224 412L365 442 502 418 700 338V640H0Z"
      />
      <path fill="#a5bea0" d="M100 446H600L700 640H0Z" />
      {Array.from({ length: 45 }, (_, i) => (
        <rect
          key={i}
          x={150 + rand(i) * 360}
          y={449 + rand(i + 4) * 170}
          width={rand(i + 7) * 100}
          height={1 + rand(i) * 2}
          fill="#ffe5a7"
          opacity=".65"
        />
      ))}
      {["#1e5b51", "#10463f", "#082f30"].map((color, k) => (
        <g key={k} fill={color}>
          {[false, true].map((right) => {
            const end = right ? [290, 190, 127][k] : [333, 255, 164][k];
            const y = (x: number) =>
              375 +
              76 * k +
              Math.sin(x / 65) * 12 +
              x * (0.22 + k * 0.06) +
              (right ? 14 : 0);
            return (
              <g
                key={String(right)}
                transform={right ? "translate(700 0) scale(-1 1)" : ""}
              >
                <polygon
                  points={
                    "-10,680 " +
                    Array.from({ length: 101 }, (_, i) =>
                      [(end * i) / 100, y((end * i) / 100)].join(","),
                    ).join(" ") +
                    " " +
                    (end + 50) +
                    "," +
                    (y(end) + 12)
                  }
                />
                {Array.from({ length: 100 }, (_, i) => {
                  const x = (i * end) / 100,
                    s =
                      (0.12 + rand(i + 13 * k) * 0.7) *
                      (1 + k * 1.7) *
                      (1 - x / end);
                  return (
                    <use
                      key={i}
                      href="#pine"
                      transform={
                        "translate(" +
                        x +
                        " " +
                        (y(x) - s * 70) +
                        ") scale(" +
                        s +
                        ")"
                      }
                    />
                  );
                })}
              </g>
            );
          })}
        </g>
      ))}
      <path
        stroke="#123f39"
        strokeWidth="3"
        fill="none"
        strokeLinecap="round"
        d="M354 215q10 0 16 8 5-10 17-12m-71 27q7-1 12 5 4-7 11-8m54-45q6 0 10 4 4-6 10-7"
      />
      <rect width="700" height="640" filter="url(#paper)" opacity=".095" />
    </svg>
  );
}

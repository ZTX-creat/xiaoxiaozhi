const MAP_W = 1279
const MAP_H = 1645

export default function CampusMap({ points }: { points: number[][] }) {
  if (!points || points.length < 2) return null

  const xs = points.map((point) => point[0])
  const ys = points.map((point) => point[1])

  // 把视角裁到路线附近，路线短的时候也能看清
  const pad = 170
  let x = Math.max(0, Math.min(...xs) - pad)
  let y = Math.max(0, Math.min(...ys) - pad)
  let right = Math.min(MAP_W, Math.max(...xs) + pad)
  let bottom = Math.min(MAP_H, Math.max(...ys) + pad)

  const width = Math.min(MAP_W, Math.max(right - x, 560))
  const height = Math.min(MAP_H, Math.max(bottom - y, 680))
  x = Math.min(Math.max(0, right - width), MAP_W - width)
  y = Math.min(Math.max(0, bottom - height), MAP_H - height)

  const polyline = points.map((point) => point.join(',')).join(' ')

  return (
    <div className="campus-map" style={{ aspectRatio: `${width} / ${height}` }}>
      <svg viewBox={`${x} ${y} ${width} ${height}`} preserveAspectRatio="xMidYMid slice">
        <image href="/campus-map.jpg" x={0} y={0} width={MAP_W} height={MAP_H} />
        <polyline
          points={polyline}
          fill="none"
          stroke="#ffffff"
          strokeWidth="16"
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity="0.85"
        />
        <polyline
          points={polyline}
          fill="none"
          stroke="#2563eb"
          strokeWidth="9"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {points.map((point, index) => {
          const isStart = index === 0
          const isEnd = index === points.length - 1
          return (
            <circle
              key={index}
              cx={point[0]}
              cy={point[1]}
              r={isStart || isEnd ? 12 : 5}
              fill={isStart ? '#10b981' : isEnd ? '#ef4444' : '#ffffff'}
              stroke="#ffffff"
              strokeWidth="3"
            />
          )
        })}
      </svg>
    </div>
  )
}

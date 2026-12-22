import { statusColor } from './StatusBadge';
import type { HealthStatus } from '../types/api';

interface HealthGaugeProps {
  score: number;
  status: HealthStatus;
  size?: number;
  subtitle?: string;
}

export function HealthGauge({ score, status, size = 188, subtitle = 'Equipment Health' }: HealthGaugeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const stroke = 14;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  // 270 degree arc
  const arcLength = circumference * 0.75;
  const offset = arcLength - (clamped / 100) * arcLength;
  const color = statusColor(status);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative' }}>
      <svg width={size} height={size * 0.88} viewBox={`0 0 ${size} ${size}`}>
        <g transform={`rotate(135 ${size / 2} ${size / 2})`}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="rgba(148,163,184,0.14)"
            strokeWidth={stroke}
            strokeDasharray={`${arcLength} ${circumference}`}
            strokeLinecap="round"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeDasharray={`${arcLength} ${circumference}`}
            strokeDashoffset={offset}
            strokeLinecap="round"
            style={{ transition: 'stroke-dashoffset 0.35s ease, stroke 0.25s ease' }}
          />
        </g>
        <text
          x="50%"
          y="49%"
          textAnchor="middle"
          fill="#f1f5f9"
          fontSize="38"
          fontWeight="700"
          className="mono"
        >
          {clamped.toFixed(1)}
        </text>
        <text
          x="50%"
          y="63%"
          textAnchor="middle"
          fill="#94a3b8"
          fontSize="11.5"
          fontWeight="600"
          letterSpacing="0.06em"
        >
          {subtitle.toUpperCase()}
        </text>
      </svg>
    </div>
  );
}

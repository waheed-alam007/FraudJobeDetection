import React from 'react';

function toneFor(score, isFraud, isAnalyzing) {
  if (isAnalyzing) {
    return { ring: 'border-inkMuted/30', text: 'text-inkMuted', label: 'PENDING' };
  }
  // Fraud threshold is score > 50, so 51–59 is high risk even though it sits under 60.
  if (isFraud || score >= 60) {
    return { ring: 'border-risk', text: 'text-risk', label: 'HIGH RISK' };
  }
  if (score >= 30) {
    return { ring: 'border-brass', text: 'text-brass', label: 'SUSPICIOUS' };
  }
  return { ring: 'border-safe', text: 'text-safe', label: 'LOW RISK' };
}

export default function RiskMeter({ score, isFraud, isAnalyzing }) {
  const tone = toneFor(score, isFraud, isAnalyzing);

  return (
    <div className="flex flex-col items-center">
      <div
        key={isAnalyzing ? 'pending' : `${score}-${isFraud}`}
        className={`relative w-40 h-40 rounded-full border-4 ${tone.ring} flex flex-col items-center justify-center -rotate-3 ${!isAnalyzing ? 'stamp-in' : ''}`}
      >
        <div className={`absolute inset-[6px] rounded-full border border-dashed ${tone.ring} opacity-60`}></div>
        <span className={`font-display text-4xl font-semibold ${tone.text} leading-none`}>
          {isAnalyzing ? '—' : Math.round(score)}
        </span>
        <span className={`font-mono text-[10px] tracking-wider mt-1 ${tone.text} opacity-80`}>
          {isAnalyzing ? 'ANALYZING' : '/ 100'}
        </span>
      </div>
      <span className={`font-mono text-xs tracking-[0.2em] uppercase mt-4 ${tone.text}`}>
        {tone.label}
      </span>
    </div>
  );
}

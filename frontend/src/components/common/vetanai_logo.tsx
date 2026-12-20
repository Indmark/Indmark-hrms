import React from 'react';
import fullImage from '../../assets/image/vetanai_full.png';
import horizontalImage from '../../assets/image/vetanai_horizontal.png';
import iconImage from '../../assets/image/vetanai_icon.png';

export interface VetanAILogoProps {
  className?: string;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  /**
   * full: emblem + name + "AI-first HRMS platform" tagline (sign-in screens)
   * horizontal: emblem + name (navbar and headers)
   * icon: emblem only
   */
  variant?: 'full' | 'horizontal' | 'icon';
}

/** Image heights in px for each size. */
const HEIGHTS = { xs: 24, sm: 32, md: 44, lg: 64, xl: 88 } as const;

export const VetanAILogo: React.FC<VetanAILogoProps> = ({ className = '', size = 'md', variant = 'horizontal' }) => {
  const height = HEIGHTS[size] ?? HEIGHTS.md;
  const src = variant === 'full' ? fullImage : variant === 'icon' ? iconImage : horizontalImage;

  return (
    <img
      src={src}
      alt="VetanAI"
      title="VetanAI"
      className={`inline-block object-contain select-none shrink-0 ${className}`}
      style={{ height, maxWidth: '100%' }}
      draggable={false}
    />
  );
};

'use client';

import { motion } from 'framer-motion';
import { cn } from '@/lib/utils';
import type { HTMLAttributes } from 'react';
import type { Variants } from 'framer-motion';

interface BlurInProps extends HTMLAttributes<HTMLSpanElement> {
  word: string;
  className?: string;
  variant?: Variants;
  duration?: number;
}

const BlurIn = ({ word, className, variant, duration = 1 }: BlurInProps) => {
  const defaultVariants = {
    hidden: { filter: 'blur(10px)', opacity: 0 },
    visible: { filter: 'blur(0px)', opacity: 1 },
  };
  const combinedVariants = variant || defaultVariants;

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      transition={{ duration }}
      variants={combinedVariants}
      className={cn(
        'font-display text-center text-4xl font-bold tracking-[-0.02em] drop-shadow-sm md:text-7xl md:leading-[5rem]',
        className,
      )}
    >
      {word}
    </motion.div>
  );
};

export { BlurIn };

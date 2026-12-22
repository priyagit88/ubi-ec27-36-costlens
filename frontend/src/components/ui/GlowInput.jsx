import { motion, useMotionTemplate, useMotionValue } from 'motion/react'
import { forwardRef, useState } from 'react'
import { cn } from './cn'

// Input, from Aceternity UI (ui.aceternity.com/components/input), ported to JS: a soft glow follows the
// pointer around the field's edge. `children` are drawn inside the field (e.g. a show-password button).
export const GlowInput = forwardRef(function GlowInput({ className, children, ...props }, ref) {
  const [visible, setVisible] = useState(false)
  const mouseX = useMotionValue(0)
  const mouseY = useMotionValue(0)
  const background = useMotionTemplate`radial-gradient(${visible ? '110px' : '0px'} circle at ${mouseX}px ${mouseY}px, #8b6a4e, transparent 80%)`

  function handleMouseMove({ currentTarget, clientX, clientY }) {
    const { left, top } = currentTarget.getBoundingClientRect()
    mouseX.set(clientX - left)
    mouseY.set(clientY - top)
  }

  return (
    <motion.div
      style={{ background }}
      onMouseMove={handleMouseMove}
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
      className="glow-input group/input relative rounded-[10px] p-[2px] transition duration-300"
    >
      <input ref={ref} className={cn('glow-input__field', className)} {...props} />
      {children}
    </motion.div>
  )
})

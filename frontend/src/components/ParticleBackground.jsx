import { useEffect, useRef } from 'react'

export default function ParticleBackground({
    color = '224, 121, 73', // Site orange accent (#e07949 / #E38A54)
    dotRadius = 2.5,
    gridSpacing = 34,
    maxDistance = 140,
    pushForce = 45,
    lerpFactor = 0.08,
    idleTimeout = 240 // Time in ms before cursor is considered idle
}) {
    const canvasRef = useRef(null)

    useEffect(() => {
        const canvas = canvasRef.current
        if (!canvas) return

        const ctx = canvas.getContext('2d')
        if (!ctx) return

        let animationFrameId = null
        let dots = []
        const mouse = { x: -1000, y: -1000, active: false }
        let lastMoveTimestamp = 0

        const idleOpacity = 0.03
        const staticOpacity = 0.04

        const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
        const isTouchOnlyDevice =
            window.matchMedia('(pointer: coarse)').matches &&
            window.matchMedia('(hover: none)').matches

        const initDots = (width, height) => {
            dots = []
            const cols = Math.ceil(width / gridSpacing) + 1
            const rows = Math.ceil(height / gridSpacing) + 1

            for (let i = 0; i < cols; i++) {
                for (let j = 0; j < rows; j++) {
                    const originX = i * gridSpacing
                    const originY = j * gridSpacing
                    const initialOpacity =
                        prefersReducedMotion || isTouchOnlyDevice ? staticOpacity : idleOpacity

                    dots.push({
                        originX,
                        originY,
                        x: originX,
                        y: originY,
                        targetX: originX,
                        targetY: originY,
                        opacity: initialOpacity,
                        targetOpacity: initialOpacity,
                        radius: dotRadius
                    })
                }
            }
        }

        const render = () => {
            animationFrameId = null
            const width = window.innerWidth
            const height = window.innerHeight
            const now = performance.now()
            const isMoving = mouse.active && (now - lastMoveTimestamp) < idleTimeout

            ctx.clearRect(0, 0, width, height)

            let needsAnotherFrame = false

            for (let i = 0; i < dots.length; i++) {
                const dot = dots[i]

                if (!prefersReducedMotion && !isTouchOnlyDevice) {
                    const dx = dot.originX - mouse.x
                    const dy = dot.originY - mouse.y
                    const dist = Math.sqrt(dx * dx + dy * dy)

                    // Dots react when cursor is actively moving within influence radius
                    if (dist < maxDistance && isMoving) {
                        const factor = 1 - dist / maxDistance
                        const angle = Math.atan2(dy, dx)
                        const push = factor * pushForce

                        dot.targetX = dot.originX + Math.cos(angle) * push
                        dot.targetY = dot.originY + Math.sin(angle) * push
                        dot.targetOpacity = idleOpacity + factor * 0.75
                    } else {
                        dot.targetX = dot.originX
                        dot.targetY = dot.originY
                        dot.targetOpacity = idleOpacity
                    }

                    const deltaX = dot.targetX - dot.x
                    const deltaY = dot.targetY - dot.y
                    const deltaOpacity = dot.targetOpacity - dot.opacity

                    dot.x += deltaX * lerpFactor
                    dot.y += deltaY * lerpFactor
                    dot.opacity += deltaOpacity * lerpFactor

                    if (
                        isMoving ||
                        Math.abs(deltaX) > 0.05 ||
                        Math.abs(deltaY) > 0.05 ||
                        Math.abs(deltaOpacity) > 0.002
                    ) {
                        needsAnotherFrame = true
                    } else {
                        dot.x = dot.targetX
                        dot.y = dot.targetY
                        dot.opacity = dot.targetOpacity
                    }
                } else {
                    dot.x = dot.originX
                    dot.y = dot.originY
                    dot.opacity = staticOpacity
                }

                if (dot.opacity > 0.005) {
                    ctx.fillStyle = `rgba(${color}, ${dot.opacity})`
                    ctx.beginPath()
                    ctx.arc(dot.x, dot.y, dot.radius, 0, Math.PI * 2)
                    ctx.fill()
                }
            }

            if (needsAnotherFrame && !prefersReducedMotion && !isTouchOnlyDevice) {
                animationFrameId = requestAnimationFrame(render)
            }
        }

        const startAnimation = () => {
            if (animationFrameId === null) {
                animationFrameId = requestAnimationFrame(render)
            }
        }

        const handleResize = () => {
            const width = window.innerWidth
            const height = window.innerHeight
            const dpr = window.devicePixelRatio || 1

            canvas.width = width * dpr
            canvas.height = height * dpr
            canvas.style.width = `${width}px`
            canvas.style.height = `${height}px`

            ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
            initDots(width, height)
            render()
        }

        const handlePointerMove = (e) => {
            if (isTouchOnlyDevice || prefersReducedMotion) return
            if (e.pointerType === 'touch') return

            mouse.x = e.clientX
            mouse.y = e.clientY
            mouse.active = true
            lastMoveTimestamp = performance.now()
            startAnimation()
        }

        const handleMouseLeave = () => {
            mouse.x = -1000
            mouse.y = -1000
            mouse.active = false
            startAnimation()
        }

        const handleMouseOut = (e) => {
            if (!e.relatedTarget && !e.toElement) {
                handleMouseLeave()
            }
        }

        const handleTouchStart = () => {
            mouse.active = false
        }

        if (!isTouchOnlyDevice && !prefersReducedMotion) {
            window.addEventListener('pointermove', handlePointerMove, { passive: true })
            document.addEventListener('mouseleave', handleMouseLeave)
            window.addEventListener('mouseout', handleMouseOut)
            window.addEventListener('blur', handleMouseLeave)
            window.addEventListener('touchstart', handleTouchStart, { passive: true })
        }
        window.addEventListener('resize', handleResize)

        handleResize()

        return () => {
            if (animationFrameId !== null) {
                cancelAnimationFrame(animationFrameId)
            }
            window.removeEventListener('pointermove', handlePointerMove)
            document.removeEventListener('mouseleave', handleMouseLeave)
            window.removeEventListener('mouseout', handleMouseOut)
            window.removeEventListener('blur', handleMouseLeave)
            window.removeEventListener('touchstart', handleTouchStart)
            window.removeEventListener('resize', handleResize)
        }
    }, [color, dotRadius, gridSpacing, maxDistance, pushForce, lerpFactor, idleTimeout])

    return (
        <canvas
            ref={canvasRef}
            aria-hidden="true"
            className="particle-background-canvas"
            style={{
                position: 'fixed',
                top: 0,
                left: 0,
                width: '100vw',
                height: '100vh',
                pointerEvents: 'none',
                userSelect: 'none',
                zIndex: 0
            }}
        />
    )
}

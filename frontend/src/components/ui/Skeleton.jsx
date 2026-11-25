// Use as a layout placeholder while its matching content is loading.
export default function Skeleton({ className = '', width, height, variant = 'line', ...props }) {
  const style = { ...(width ? { width } : {}), ...(height ? { height } : {}) }
  return <span aria-hidden="true" className={`skeleton skeleton-${variant} ${className}`.trim()} style={style} {...props} />
}

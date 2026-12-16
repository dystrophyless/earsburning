export function SiteHeader() {
  return (
    <header className="site-header">
      <picture>
        <source srcSet="/brand/earsburning-dark.svg" media="(prefers-color-scheme: dark)" />
        <img className="logo" src="/brand/earsburning-light.svg" alt="EarsBurning" width={148} height={32} />
      </picture>
    </header>
  );
}

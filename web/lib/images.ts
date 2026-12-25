const PHOTOS = [
  "/images/restaurant-1.jpg",
  "/images/restaurant-2.jpg",
  "/images/restaurant-3.jpg",
  "/images/restaurant-4.jpg",
  "/images/dish-paneer.jpg",
  "/images/dish-dosa.jpg",
  "/images/menu-hero.jpg",
  "/images/stitch-photo.jpg",
];

export function photoFor(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  return PHOTOS[Math.abs(hash) % PHOTOS.length];
}

export const HERO_PANEER = "/images/hero-paneer.jpg";
export const HERO_DOSA = "/images/hero-dosa.jpg";

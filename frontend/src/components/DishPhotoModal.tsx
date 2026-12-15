import React, { useEffect, useState } from 'react';
import { ExternalLink, Image as ImageIcon, X } from 'lucide-react';
import { api } from '../api';

interface Props {
  dishId?: number | null;
  dishName: string | null;
  onClose: () => void;
}

export const DishPhotoModal: React.FC<Props> = ({
  dishId = null,
  dishName,
  onClose,
}) => {
  const [loading, setLoading] = useState(false);
  const [images, setImages] = useState<Array<{ url: string; title: string }>>([]);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [searchUrl, setSearchUrl] = useState('');
  const [marmitonUrl, setMarmitonUrl] = useState('');
  const [mealieUrl, setMealieUrl] = useState<string | null>(null);
  const [imageSource, setImageSource] = useState<string | null>(null);

  useEffect(() => {
    if (!dishName) return;
    setLoading(true);
    setImages([]);
    setSelectedIdx(0);
    setMealieUrl(null);
    setImageSource(null);
    setSearchUrl(
      `https://www.google.com/search?tbm=isch&q=${encodeURIComponent(
        `${dishName} recette`
      )}`
    );
    setMarmitonUrl(
      `https://www.marmiton.org/recettes/recherche.aspx?aqt=${encodeURIComponent(
        dishName.split(/[&+(,]/)[0].trim() || dishName
      )}`
    );

    let cancelled = false;
    api
      .getDishPreviewImages(dishName, dishId)
      .then((res) => {
        if (cancelled) return;
        setImages(res.images);
        if (res.search_url) setSearchUrl(res.search_url);
        if (res.marmiton_url) setMarmitonUrl(res.marmiton_url);
        setMealieUrl(res.mealie_url || null);
        setImageSource(res.source || null);
      })
      .catch(() => {
        if (!cancelled) setImages([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [dishId, dishName]);

  useEffect(() => {
    if (!dishName) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [dishName, onClose]);

  if (!dishName) return null;

  const activeImage = images[selectedIdx] || images[0];

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white border border-warmborder rounded-2xl w-full max-w-md shadow-xl overflow-hidden flex flex-col"
      >
        <div className="px-4 py-3.5 border-b border-warmborder flex items-center justify-between bg-linen/70 gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <ImageIcon className="w-4 h-4 text-terracotta shrink-0" />
            <h2 className="font-semibold text-sm text-charcoal truncate">
              {dishName}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-200/70 shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          {loading ? (
            <div className="aspect-[4/3] w-full rounded-xl bg-linen animate-pulse flex flex-col items-center justify-center gap-2 text-xs text-stone-500">
              <ImageIcon className="w-6 h-6 text-stone-300" />
              <span>Recherche des photos sur Marmiton...</span>
            </div>
          ) : activeImage ? (
            <div className="space-y-2.5">
              <a
                href={searchUrl}
                target="_blank"
                rel="noopener noreferrer"
                title="Cliquer pour ouvrir la recherche Google Images dans un nouvel onglet"
                className="group relative block aspect-[4/3] w-full rounded-xl overflow-hidden border border-warmborder bg-stone-100"
              >
                <img
                  src={activeImage.url}
                  alt={dishName}
                  className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-200"
                />
                {imageSource === 'mealie' && (
                  <span className="absolute top-2.5 left-2.5 inline-flex items-center px-2 py-0.5 rounded-full bg-sage text-white text-[10px] font-semibold shadow-sm">
                    Mealie
                  </span>
                )}
                <span className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-black/70 text-white text-[11px] font-medium backdrop-blur-sm group-hover:bg-terracotta transition">
                  Ouvrir la recherche
                  <ExternalLink className="w-3 h-3" />
                </span>
              </a>

              {images.length > 1 && (
                <div className="flex items-center gap-2 justify-center">
                  {images.map((img, idx) => (
                    <button
                      key={img.url}
                      type="button"
                      onClick={() => setSelectedIdx(idx)}
                      className={`w-16 h-12 rounded-lg overflow-hidden border-2 transition ${
                        idx === selectedIdx
                          ? 'border-terracotta'
                          : 'border-transparent opacity-70 hover:opacity-100'
                      }`}
                    >
                      <img
                        src={img.url}
                        alt={img.title}
                        className="w-full h-full object-cover"
                      />
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="aspect-[4/3] w-full rounded-xl bg-linen/70 border border-warmborder flex flex-col items-center justify-center text-center p-5 gap-2">
              <ImageIcon className="w-7 h-7 text-stone-400" />
              <p className="text-xs text-stone-600">
                Aucun aperçu trouvé automatiquement pour ce plat maison.
              </p>
              <p className="text-[11px] text-stone-400">
                Utilisez les boutons ci-dessous pour ouvrir directement Marmiton ou
                Google Images.
              </p>
            </div>
          )}

          {mealieUrl && (
            <a
              href={mealieUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl text-xs font-semibold bg-sage text-white hover:bg-sage/90 shadow-sm transition"
            >
              Ouvrir la recette dans Mealie
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}

          <div className="grid grid-cols-2 gap-2">
            <a
              href={marmitonUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl text-xs font-semibold border border-warmborder text-charcoal hover:bg-linen transition"
            >
              Marmiton
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
            <a
              href={searchUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl text-xs font-semibold bg-terracotta text-white hover:bg-terracotta-hover shadow-sm transition"
            >
              Google Images
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
};

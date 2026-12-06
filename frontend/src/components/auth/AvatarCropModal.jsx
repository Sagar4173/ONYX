import Cropper from "react-easy-crop";
import { motion, AnimatePresence } from "framer-motion";
import {
  PhotoIcon,
  XMarkIcon,
  CameraIcon,
  ArrowsPointingOutIcon,
  TrashIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import { CheckIcon } from "@heroicons/react/24/solid";

const secondaryButton =
  "inline-flex items-center justify-center gap-2 rounded-onyx border border-gray-700 px-4 py-2 text-[12px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50";

export const AvatarCropModal = ({
  showAvatarModal,
  avatarSource,
  crop,
  zoom,
  croppedAreaPixels,
  savingAvatar,
  avatarPreview,
  user,
  fileInputRef,
  handleCancelAvatarEdit,
  handleSaveAvatar,
  handleRemoveAvatar,
  onCropComplete,
  setCrop,
  setZoom,
  handleAvatarSelect: _handleAvatarSelect,
}) => {
  return (
    <AnimatePresence>
      {showAvatarModal && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4"
        >
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            role="dialog"
            aria-modal="true"
            aria-label="Edit avatar"
            className="w-full max-w-xl overflow-hidden rounded-panel border border-gray-800/90 bg-[#0e1011] shadow-raised"
          >
            <div className="flex items-center justify-between border-b border-gray-800/80 px-5 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
                  <PhotoIcon className="h-4 w-4 text-brass-300" aria-hidden="true" />
                </div>
                <div>
                  <p className="eyebrow text-gray-500">Profile image</p>
                  <h3 className="mt-0.5 font-display text-xl leading-none tracking-tight text-white">
                    Edit avatar
                  </h3>
                </div>
              </div>
              <button
                onClick={handleCancelAvatarEdit}
                aria-label="Cancel avatar edit"
                className="rounded-sm p-2 text-gray-500 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <XMarkIcon className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="relative flex h-80 items-center justify-center bg-[#0b0c0d]">
              {avatarSource ? (
                <Cropper
                  image={avatarSource}
                  crop={crop}
                  zoom={zoom}
                  minZoom={1}
                  maxZoom={3}
                  aspect={1}
                  cropShape="round"
                  showGrid={false}
                  objectFit="vertical-cover"
                  restrictPosition={true}
                  onCropChange={setCrop}
                  onZoomChange={setZoom}
                  onCropComplete={onCropComplete}
                  style={{ containerStyle: { backgroundColor: "#0b0c0d" } }}
                />
              ) : (
                <div className="flex flex-col items-center gap-5 p-6 text-center">
                  <div className="flex h-44 w-44 items-center justify-center overflow-hidden rounded-full border border-gray-700 bg-[#111214]">
                    {avatarPreview || user?.avatar_url ? (
                      <img
                        src={avatarPreview || user?.avatar_url}
                        alt="Current avatar"
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <PhotoIcon className="h-12 w-12 text-gray-700" aria-hidden="true" />
                    )}
                  </div>
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-2 rounded-onyx border border-brass-500/30 px-4 py-2 text-[12px] font-medium text-brass-300 transition-colors hover:border-brass-500/60 hover:bg-brass-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
                  >
                    <CameraIcon className="h-4 w-4" aria-hidden="true" />
                    Upload new photo
                  </button>
                </div>
              )}
            </div>

            {avatarSource && (
              <div className="border-t border-gray-800/80 px-5 py-4">
                <div className="flex items-center gap-4">
                  <ArrowsPointingOutIcon
                    className="h-4 w-4 shrink-0 text-gray-500"
                    aria-hidden="true"
                  />
                  <input
                    type="range"
                    min={1}
                    max={3}
                    step={0.05}
                    value={zoom}
                    onChange={(e) => setZoom(Number(e.target.value))}
                    aria-label="Zoom"
                    className="h-1 flex-1 cursor-pointer appearance-none rounded-full bg-gray-800 accent-brass-500"
                  />
                  <span className="w-12 text-right font-mono text-[11px] text-gray-500">
                    {Math.round(zoom * 100)}%
                  </span>
                </div>
              </div>
            )}

            <div className="border-t border-gray-800/80 px-5 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  {(avatarPreview || user?.avatar_url) && (
                    <button
                      onClick={handleRemoveAvatar}
                      disabled={savingAvatar}
                      className="inline-flex items-center gap-2 rounded-onyx border border-red-900/60 px-3.5 py-2 text-[12px] font-medium text-red-300 transition-colors hover:border-red-800 hover:bg-red-950/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <TrashIcon className="h-3.5 w-3.5" aria-hidden="true" />
                      Remove
                    </button>
                  )}
                  {avatarSource && (
                    <button
                      onClick={() => fileInputRef.current?.click()}
                      className={secondaryButton}
                    >
                      <CameraIcon className="h-3.5 w-3.5" aria-hidden="true" />
                      Change
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={handleCancelAvatarEdit}
                    disabled={savingAvatar}
                    className={secondaryButton}
                  >
                    Cancel
                  </button>
                  {avatarSource && (
                    <button
                      onClick={handleSaveAvatar}
                      disabled={savingAvatar || !croppedAreaPixels}
                      className="inline-flex items-center justify-center gap-2 rounded-onyx bg-brass-500 px-4 py-2 text-[12px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {savingAvatar ? (
                        <>
                          <ArrowPathIcon className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          Saving...
                        </>
                      ) : (
                        <>
                          <CheckIcon className="h-3.5 w-3.5" aria-hidden="true" />
                          Save avatar
                        </>
                      )}
                    </button>
                  )}
                </div>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

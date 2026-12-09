// Profile page: preview of the new picture, cropped to a square and reduced to 256 px in the
// browser before upload (phone photos are several MB; the server accepts at most 1 MB).
(function () {
  const input = document.getElementById('id_avatar');
  const preview = document.getElementById('avatarPreview');
  if (!(input instanceof HTMLInputElement) || !preview) return;
  const SIZE = 256;

  function toBlob(canvas, type) {
    return new Promise((resolve) => canvas.toBlob(resolve, type, 0.9));
  }

  async function shrink(file) {
    const bitmap = await createImageBitmap(file);
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = SIZE;
    canvas
      .getContext('2d')
      .drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, SIZE, SIZE);
    bitmap.close?.();
    let blob = await toBlob(canvas, 'image/webp');
    if (!blob || blob.type !== 'image/webp') blob = await toBlob(canvas, 'image/png');
    const ext = blob.type === 'image/webp' ? 'webp' : 'png';
    return new File([blob], `avatar.${ext}`, { type: blob.type });
  }

  function show(file) {
    const avatar = preview.querySelector('.avatar');
    const img = document.createElement('img');
    img.alt = '';
    img.src = URL.createObjectURL(file);
    avatar.replaceChildren(img);
  }

  input.addEventListener('change', async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    const remove = document.getElementById('id_remove_avatar');
    if (remove instanceof HTMLInputElement) remove.checked = false;
    try {
      const small = await shrink(file);
      const transfer = new DataTransfer();
      transfer.items.add(small);
      input.files = transfer.files;
      show(small);
    } catch {
      show(file); // the server checks the format and the size anyway
    }
  });
})();

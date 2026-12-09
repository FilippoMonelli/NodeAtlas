// Attachments of a documentation page: the "Attach…" button, and files pasted or dropped into the text.
// Each uploaded file comes back with the Markdown that shows it, which goes into the text at the cursor.

export function enableUploads({ form, input, toolbar, status, msg, csrf, insert }) {
  const url = form.dataset.uploadUrl; // only a saved page has attachments
  if (!url) return;

  async function upload(files) {
    if (!files.length) return;
    const body = new FormData();
    for (const file of files) body.append('file', file, file.name || 'image.png');
    status.textContent = msg('Uploading', { n: files.length });
    status.classList.remove('error');
    try {
      const response = await fetch(url, {
        method: 'POST',
        body,
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': csrf(), 'X-Requested-With': 'fetch' },
      });
      const answer = await response.json().catch(() => ({ files: [], problems: [msg('UploadError')] }));
      if (answer.files && answer.files.length) insert(answer.files.map((f) => f.markdown).join('\n'));
      const problems = answer.problems || [];
      status.textContent = problems.length ? problems.join(' ') : msg('Uploaded', { n: answer.files.length });
      status.classList.toggle('error', problems.length > 0);
    } catch {
      status.textContent = msg('UploadError');
      status.classList.add('error');
    }
  }

  const picker = toolbar.querySelector('[data-upload]');
  if (picker) {
    picker.addEventListener('change', () => {
      upload([...picker.files]);
      picker.value = '';
    });
  }
  input.addEventListener('paste', (event) => {
    const files = [...(event.clipboardData ? event.clipboardData.files : [])];
    if (!files.length) return;
    event.preventDefault();
    upload(files);
  });
  input.addEventListener('dragover', (event) => {
    if (event.dataTransfer && [...event.dataTransfer.types].includes('Files')) {
      event.preventDefault();
      input.classList.add('drop');
    }
  });
  input.addEventListener('dragleave', () => input.classList.remove('drop'));
  input.addEventListener('drop', (event) => {
    input.classList.remove('drop');
    const files = [...(event.dataTransfer ? event.dataTransfer.files : [])];
    if (!files.length) return;
    event.preventDefault();
    upload(files);
  });
}

const authTabs = document.querySelectorAll('[data-auth-tab]');
const authForms = document.querySelectorAll('[data-auth-form]');

authTabs.forEach((tab) => {
  tab.addEventListener('click', () => {
    const mode = tab.dataset.authTab;
    authTabs.forEach((item) => item.classList.toggle('active', item === tab));
    authForms.forEach((form) => form.classList.toggle('hidden', form.dataset.authForm !== mode));
  });
});

const fileInput = document.getElementById('file-input');
const selectedFile = document.getElementById('selected-file');
const uploadForm = document.getElementById('upload-form');
const message = document.getElementById('message');

if (fileInput && selectedFile) {
  fileInput.addEventListener('change', () => {
    selectedFile.textContent = fileInput.files[0]?.name || 'Выбрать файл';
  });
}

if (uploadForm) {
  uploadForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    message.className = 'message';
    message.textContent = 'Проверяю содержимое и загружаю…';

    try {
      const response = await fetch('/api/files/upload', {
        method: 'POST',
        body: new FormData(uploadForm),
      });
      const payload = await response.json();
      if (!response.ok) {
        message.className = 'message error';
        message.textContent = payload.detail || 'Не удалось загрузить файл';
        return;
      }
      message.className = 'message success';
      message.textContent = 'Файл сохранён. Обновляю индекс…';
      window.location.reload();
    } catch (error) {
      message.className = 'message error';
      message.textContent = 'Сервис недоступен. Повторите попытку.';
    }
  });
}

const deleteMessage = document.getElementById('delete-message');

document.querySelectorAll('[data-delete-id]').forEach((button) => {
  button.addEventListener('click', async () => {
    button.disabled = true;
    deleteMessage.textContent = '';
    try {
      const response = await fetch(`/api/files/${button.dataset.deleteId}`, { method: 'DELETE' });
      if (response.ok) {
        window.location.reload();
        return;
      }
      const payload = await response.json();
      deleteMessage.textContent = payload.detail || 'Не удалось удалить файл.';
    } catch (error) {
      deleteMessage.textContent = 'Не удалось удалить файл. Повторите попытку.';
    } finally {
      button.disabled = false;
    }
  });
});

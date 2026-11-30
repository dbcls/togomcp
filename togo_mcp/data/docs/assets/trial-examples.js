// Page integration for the pinned trial widget. Keep the generated widget intact.
export function installTrialExamples(widget) {
  const doc = widget.ownerDocument;
  const win = doc.defaultView;
  const ja = doc.documentElement.lang.startsWith('ja');
  const text = ja ? {
    try: 'この質問を試す', hint: 'クリックするとお試しチャットに送信します。',
    replace: '入力中の文章をこの例題に置き換えて送信しますか？',
    loading: 'ツールを読み込んでいます…', busy: 'チャットの応答を待っています。',
    unavailable: '送信できません。チャット内の利用状況を確認してください。',
    tools: 'ツールを利用できません。チャットのTools欄を確認し、必要に応じてページを再読み込みしてください。',
    changed: '入力内容が変更されたため送信しませんでした。もう一度選んでください。'
  } : {
    try: 'Try this prompt', hint: 'Click to send this question to the trial chat.',
    replace: 'Replace your unsent message with this example and send it?',
    loading: 'Loading tools…', busy: 'Waiting for the chat response.',
    unavailable: 'Cannot send. Check availability in the chat.',
    tools: 'Tools are unavailable. Check the chat Tools list and reload the page if needed.',
    changed: 'Your draft changed, so nothing was sent. Select the example again.'
  };
  const panel = widget.querySelector('#llm-meta-widget-chat');
  const input = widget.querySelector('.lmw-input');
  const form = widget.querySelector('.lmw-form');
  const send = widget.querySelector('.lmw-send');
  const list = widget.querySelector('.lmw-tools-list');
  if (!panel || !input || !form || !send || !list) return;
  const entries = [];
  let pending = false;
  const limitReached = () => panel.querySelectorAll('.message.user').length >= Number(widget.getAttribute('max-exchanges') || 4);
  const openChat = () => {
    if (win.getComputedStyle(panel).display === 'none') widget.querySelector('#llm-meta-widget-toggle').click();
  };
  function sync() {
    const busy = pending || (send.disabled && !limitReached());
    for (const {button} of entries) button.disabled = busy;
  }
  function toolsReady() {
    return new Promise(resolve => {
      let timer;
      const observer = new win.MutationObserver(check);
      function done(ok) { observer.disconnect(); win.clearTimeout(timer); resolve(ok); }
      function check() {
        if (list.querySelector('input[type="checkbox"]:checked')) done(true);
        else if (list.querySelector('input[type="checkbox"]') || /No hub-registered/.test(list.textContent)) done(false);
      }
      observer.observe(list, {childList: true, subtree: true, attributes: true});
      timer = win.setTimeout(() => done(false), 15000);
      check();
    });
  }
  for (const prompt of doc.querySelectorAll('.example-prompt')) {
    const copy = prompt.cloneNode(true);
    copy.querySelector('strong')?.remove();
    const question = copy.textContent.trim();
    if (!question) continue;
    const button = doc.createElement('button');
    button.type = 'button';
    button.className = 'trial-example-button';
    button.textContent = '💬 ' + text.try;
    button.title = text.hint;
    const status = doc.createElement('span');
    status.className = 'trial-example-status';
    status.setAttribute('role', 'status');
    status.textContent = text.hint;
    prompt.append(button, status);
    entries.push({button, status});
    button.addEventListener('click', async () => {
      openChat();
      const unavailable = () => widget.querySelector('.lmw-exchange-limit')?.textContent || text.unavailable;
      if (pending || send.disabled || input.disabled) {
        status.textContent = limitReached() ? unavailable() : text.busy;
        return;
      }
      const draft = input.value;
      if (draft.trim() && !win.confirm(text.replace)) return;
      pending = true;
      sync();
      status.textContent = text.loading;
      try {
        if (!await toolsReady()) { status.textContent = text.tools; return; }
        if (input.value !== draft) { status.textContent = text.changed; return; }
        if (send.disabled || input.disabled) { status.textContent = unavailable(); return; }
        input.value = question;
        input.dispatchEvent(new win.Event('input', {bubbles: true}));
        form.requestSubmit();
        status.textContent = '';
        input.focus();
      } finally {
        pending = false;
        sync();
      }
    });
  }
  new win.MutationObserver(sync).observe(send, {attributes: true, attributeFilter: ['disabled']});
  sync();
}

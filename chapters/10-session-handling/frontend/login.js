// Chapter 8: login page ka JavaScript.
// Wahi qaaida: string concatenation sirf, backtick nahi,
// function handlers, .then() chains, aur textContent hamesha.

document.getElementById('login-form').addEventListener('submit', function (event) {
  event.preventDefault();
  var messageDiv = document.getElementById('message');
  var loginButton = document.getElementById('login-button');
  messageDiv.textContent = '';
  loginButton.disabled = true;
  var payload = {
    username: document.getElementById('username').value.trim(),
    password: document.getElementById('password').value
  };
  fetch('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
    .then(function (res) {
      return res.json().then(function (data) {
        return {
          ok: res.ok,
          status: res.status,
          retryAfter: res.headers.get('Retry-After'),
          data: data
        };
      });
    })
    .then(function (result) {
      loginButton.disabled = false;
      if (result.ok) {
        // Chapter 10: token localStorage mein rakho aur feed par
        // jao. Kamzori saaf hai: localStorage JavaScript parh
        // sakta hai, is liye XSS ho to token chori ho sakta hai.
        // Production mein HttpOnly cookie hoti hai jo JavaScript
        // parh hi nahi sakta — wo Chapter 11 hai.
        localStorage.setItem('social_lab_token', result.data.token);
        localStorage.setItem('social_lab_username', result.data.username);
        messageDiv.textContent = 'Login successful, welcome ' + result.data.username;
        messageDiv.style.color = 'green';
        window.location.href = '/static/feed.html';
      } else if (result.status === 429) {
        // Chapter 7 ka rate limit ab screen par nazar aata hai.
        // Retry-After header server batata hai, page andaza nahi lagata.
        var wait = result.retryAfter || '60';
        messageDiv.textContent = result.data.detail +
          ' (rate limit, try again after ' + wait + ' seconds)';
        messageDiv.style.color = 'red';
      } else {
        // 401 par server jaan boojh kar aik hi jumla deta hai:
        // invalid username or password. Page bhi wahi dikhata hai.
        // Ye mat batao ke username sahi tha ya password ghalat,
        // warna hamlaawar ko muft ki maloomat mil jati hai.
        messageDiv.textContent = result.data.detail || 'Login failed';
        messageDiv.style.color = 'red';
      }
    })
    .catch(function () {
      loginButton.disabled = false;
      messageDiv.textContent = 'Network error, please try again';
      messageDiv.style.color = 'red';
    });
});

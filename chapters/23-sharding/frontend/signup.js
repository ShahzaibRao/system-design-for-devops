// Chapter 8: signup page ka JavaScript.
// Qaaida (purani ghalti se seekha): string concatenation sirf,
// backtick template literal nahi, interpolation nahi. Aik SyntaxError
// poori script rok deta hai, phir na listener lagta hai na fetch jata
// hai, aur page khamosh khara rehta hai. Function handlers aur
// .then() chains istemal hue hain, taake code saada aur parhna asaan ho.

var usernameInput = document.getElementById('username');
var statusDiv = document.getElementById('username-status');
var signupButton = document.getElementById('signup-button');
var messageDiv = document.getElementById('message');
var checkTimer = null;
// Har check ka number. Jawab dair se aaye aur username tab tak badal
// chuka ho, to purana jawab phenk do, warna screen jhoot bole gi.
var checkSequence = 0;

usernameInput.addEventListener('input', function () {
  var username = usernameInput.value.trim();
  statusDiv.textContent = '';
  statusDiv.className = '';
  signupButton.disabled = false;
  checkSequence = checkSequence + 1;
  if (username.length < 3) {
    return;
  }
  // Debounce: har harf par server ko mat bulayo. User rukay to
  // 300 millisecond baad aik hi request jaye gi. Ye sahulat hai,
  // hifazat nahi: hamlaawar browser chhor kar seedha API bulaye ga,
  // is liye asal check hamesha server par hota hai.
  clearTimeout(checkTimer);
  var mySequence = checkSequence;
  checkTimer = setTimeout(function () {
    fetch('/api/v1/auth/check-username?username=' + encodeURIComponent(username))
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (mySequence !== checkSequence) {
          return;
        }
        // textContent, inner-HTML nahi: username user ka likha hua hai,
        // usay HTML samajh kar chalana XSS ka darwaza hai (Chapter 11).
        if (data.available) {
          statusDiv.textContent = 'Username available';
          statusDiv.className = 'available';
          signupButton.disabled = false;
        } else {
          statusDiv.textContent = 'Username taken';
          statusDiv.className = 'taken';
          signupButton.disabled = true;
        }
      })
      .catch(function () {
        if (mySequence !== checkSequence) {
          return;
        }
        statusDiv.textContent = 'Could not check username, try again';
        statusDiv.className = 'taken';
      });
  }, 300);
});

document.getElementById('signup-form').addEventListener('submit', function (event) {
  event.preventDefault();
  messageDiv.textContent = '';
  signupButton.disabled = true;
  var payload = {
    username: usernameInput.value.trim(),
    email: document.getElementById('email').value.trim(),
    password: document.getElementById('password').value
  };
  fetch('/api/v1/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
    .then(function (res) {
      return res.json().then(function (data) {
        return { ok: res.ok, status: res.status, data: data };
      });
    })
    .then(function (result) {
      if (result.ok) {
        messageDiv.textContent = 'Signup successful, welcome ' + result.data.username;
        messageDiv.style.color = 'green';
      } else {
        // Server ka detail dikhao, apni taraf se andaza mat lagayo.
        // 400 par username taken / email taken wahi aata hai jo
        // server ne kaha. Button wapas kholo taake user theek kar sakay.
        messageDiv.textContent = result.data.detail || 'Signup failed';
        messageDiv.style.color = 'red';
        signupButton.disabled = false;
      }
    })
    .catch(function () {
      messageDiv.textContent = 'Network error, please try again';
      messageDiv.style.color = 'red';
      signupButton.disabled = false;
    });
});

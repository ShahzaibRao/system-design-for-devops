// Chapter 12: session HttpOnly cookie mein hai, writes par
// CSRF double-submit header bhi jata hai (neeche getCsrfToken).
// Page ko token na milta hai, na chahiye: browser har request ke
// saath cookie khud bhej deta hai (same-origin fetch default).
// JavaScript document.cookie mein session cookie dekh hi nahi
// sakta, is liye page par script chal bhi jaye to token ki value
// chori nahi hoti. Lekin script cookie ke saath request phir bhi
// bhej sakta hai — us ka ilaaj CSRF chapter (12) hai.
// Qaaida wahi: concatenation sirf, backtick nahi, textContent
// hamesha, inner-HTML kabhi nahi.

var currentUsername = null;

function getCsrfToken() {
  // csrf_token cookie HttpOnly NAHI hai, jaan boojh kar: apni
  // site ka JavaScript isay parh kar header mein bhejta hai.
  // Doosri site ye value parh nahi sakti (same-origin policy),
  // is liye matching header bhej hi nahi sakti. Ye session
  // token nahi hai, is ke dikhne se session nahi milta.
  var parts = document.cookie.split(';');
  for (var i = 0; i < parts.length; i++) {
    var part = parts[i].trim();
    if (part.indexOf('csrf_token=') === 0) {
      return part.substring('csrf_token='.length);
    }
  }
  return '';
}

function csrfHeaders() {
  return {
    'Content-Type': 'application/json',
    'X-CSRF-Token': getCsrfToken()
  };
}

function goToLogin() {
  window.location.href = '/static/login.html';
}

function renderPost(post, postsDiv, incrementViews) {
  var postDiv = document.createElement('div');
  postDiv.className = 'post';

  var authorDiv = document.createElement('div');
  authorDiv.className = 'post-author';
  authorDiv.textContent = post.username;
  postDiv.appendChild(authorDiv);

  var timeDiv = document.createElement('div');
  timeDiv.className = 'post-time';
  timeDiv.textContent = post.created_at || '';
  postDiv.appendChild(timeDiv);

  var contentP = document.createElement('p');
  contentP.textContent = post.content;
  postDiv.appendChild(contentP);

  var metaDiv = document.createElement('div');
  metaDiv.className = 'post-meta';
  // Chapter 13: total aur unique saath saath. unique_views
  // null ho (Redis band ya flag off) to unique wala hisa
  // chhup jata hai, jhoota zero nahi dikhta.
  var uniqueText = (post.unique_views !== null &&
    post.unique_views !== undefined)
    ? (' | ' + post.unique_views + ' unique views') : '';
  metaDiv.textContent = post.likes_count + ' likes | ' + post.views +
    ' views' + uniqueText + ' | ' + post.comments.length + ' comments';
  postDiv.appendChild(metaDiv);

  var actionsDiv = document.createElement('div');
  actionsDiv.className = 'post-actions';
  var likeButton = document.createElement('button');
  likeButton.textContent = 'Like';
  likeButton.addEventListener('click', function () {
    fetch('/api/v1/posts/' + post.id + '/like', {
      method: 'POST',
      headers: csrfHeaders(),
      body: JSON.stringify({})
    }).then(function () { loadFeed(false); });
  });
  actionsDiv.appendChild(likeButton);
  // Chapter 16: Delete button sirf apni post par. Ye sahoolat
  // hai, hifazat nahi — button chhupane se kuch mehfooz nahi
  // hota, koi bhi haath se DELETE bhej sakta hai. Asal check
  // server par hai (403 not your post), button sirf user ko
  // batata hai wo kya kar sakta hai.
  if (post.username === currentUsername) {
    var deleteButton = document.createElement('button');
    deleteButton.textContent = 'Delete';
    deleteButton.addEventListener('click', function () {
      fetch('/api/v1/posts/' + post.id, {
        method: 'DELETE', headers: csrfHeaders()
      }).then(function () { loadFeed(false); });
    });
    actionsDiv.appendChild(deleteButton);
  }
  postDiv.appendChild(actionsDiv);

  var commentsDiv = document.createElement('div');
  post.comments.forEach(function (comment) {
    var commentP = document.createElement('p');
    commentP.textContent = comment.username + ': ' + comment.text;
    commentsDiv.appendChild(commentP);
  });
  postDiv.appendChild(commentsDiv);

  var commentInput = document.createElement('input');
  commentInput.type = 'text';
  commentInput.placeholder = 'Write a comment';
  commentInput.className = 'comment-input';
  postDiv.appendChild(commentInput);

  var commentButton = document.createElement('button');
  commentButton.textContent = 'Comment';
  commentButton.addEventListener('click', function () {
    var text = commentInput.value.trim();
    if (!text) {
      alert('Please type a comment first');
      return;
    }
    fetch('/api/v1/posts/' + post.id + '/comment', {
      method: 'POST',
      headers: csrfHeaders(),
      body: JSON.stringify({ text: text })
    }).then(function () { loadFeed(false); });
  });
  postDiv.appendChild(commentButton);

  postsDiv.appendChild(postDiv);

  if (incrementViews) {
    // View sirf page load par barhta hai, like/comment ke
    // refresh par nahi — warna har like view bhi phula deta.
    // Chapter 13: view ab authenticated hai, CSRF header lazmi.
    fetch('/api/v1/posts/' + post.id + '/view', {
      method: 'POST', headers: csrfHeaders(), body: '{}'
    });
  }
}

function loadFeed(incrementViews) {
  fetch('/api/v1/feed')
    .then(function (res) { return res.json(); })
    .then(function (posts) {
      var postsDiv = document.getElementById('posts');
      postsDiv.textContent = '';
      if (posts.length === 0) {
        postsDiv.textContent = 'No posts yet';
        return;
      }
      posts.forEach(function (post) {
        renderPost(post, postsDiv, incrementViews);
      });
    });
}

document.getElementById('create-post-form').addEventListener('submit', function (event) {
  event.preventDefault();
  var messageDiv = document.getElementById('message');
  messageDiv.textContent = '';
  var payload = {
    content: document.getElementById('post-content').value.trim()
  };
  fetch('/api/v1/posts', {
    method: 'POST',
    headers: csrfHeaders(),
    body: JSON.stringify(payload)
  })
    .then(function (res) { return res.json(); })
    .then(function (data) {
      if (data.id) {
        messageDiv.textContent = 'Post created';
        messageDiv.style.color = 'green';
        document.getElementById('post-content').value = '';
        loadFeed(false);
      } else {
        messageDiv.textContent = data.detail || 'Post failed';
        messageDiv.style.color = 'red';
      }
    });
});

document.getElementById('logout-button').addEventListener('click', function () {
  // Pehle server par session delete, phir browser saaf. Ulta order
  // ho to token copy kiya hua expiry tak chalta rahe ga.
  fetch('/api/v1/auth/logout', { method: 'POST', headers: csrfHeaders() }).then(function () { goToLogin(); })
    .catch(function () { goToLogin(); });
});

// Chapter 14: page load par pehle /me. Access token 15 minute
// ka hai, mar gaya ho to 401 aaye ga — tab page chup chaap
// refresh bulata hai (refresh cookie browser khud bhejta hai,
// CSRF header hum bhejte hain) aur /me dobara try karta hai.
// User ko kuch nazar nahi aata. Refresh bhi fail ho (7 din
// guzar gaye, ya reuse par sab revoke ho gaya) tab hi login
// page aata hai.
function loadMe() {
  return fetch('/api/v1/auth/me').then(function (res) {
    if (!res.ok) { return null; }
    return res.json();
  });
}

function initFeed() {
  loadMe().then(function (data) {
    if (data) { return data; }
    return fetch('/api/v1/auth/refresh', {
      method: 'POST', headers: csrfHeaders(), body: '{}'
    }).then(function (res) {
      if (!res.ok) { return null; }
      return loadMe();
    });
  }).then(function (data) {
    if (!data) { goToLogin(); return; }
    currentUsername = data.username;
    document.getElementById('logged-in-as').textContent =
      'Logged in as ' + currentUsername;
    loadFeed(true);
  }).catch(function () { goToLogin(); });
}

initFeed();

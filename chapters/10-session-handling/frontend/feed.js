// Chapter 10: feed page ab session ke saath hai.
// Token localStorage mein hai (login.js ne rakha tha), har write
// par Authorization: Bearer header jata hai, aur server username
// token se nikaalta hai — page ke bheje hue naam par bharosa nahi.
// Kamzori: localStorage JavaScript parh sakta hai (XSS = token
// chori). HttpOnly cookie Chapter 11 hai.
// Baaki qaaida wahi: concatenation sirf, backtick nahi,
// textContent hamesha, inner-HTML kabhi nahi.

var currentUsername = null;

function getToken() {
  return localStorage.getItem('social_lab_token');
}

function authHeaders() {
  return {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + getToken()
  };
}

function goToLogin() {
  localStorage.removeItem('social_lab_token');
  localStorage.removeItem('social_lab_username');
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
  metaDiv.textContent = post.likes_count + ' likes | ' + post.views +
    ' views | ' + post.comments.length + ' comments';
  postDiv.appendChild(metaDiv);

  var actionsDiv = document.createElement('div');
  actionsDiv.className = 'post-actions';
  var likeButton = document.createElement('button');
  likeButton.textContent = 'Like';
  likeButton.addEventListener('click', function () {
    fetch('/api/v1/posts/' + post.id + '/like', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({})
    }).then(function () { loadFeed(false); });
  });
  actionsDiv.appendChild(likeButton);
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
      headers: authHeaders(),
      body: JSON.stringify({ text: text })
    }).then(function () { loadFeed(false); });
  });
  postDiv.appendChild(commentButton);

  postsDiv.appendChild(postDiv);

  if (incrementViews) {
    // View sirf page load par barhta hai, like/comment ke
    // refresh par nahi — warna har like view bhi phula deta.
    fetch('/api/v1/posts/' + post.id + '/view', { method: 'POST' });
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
    headers: authHeaders(),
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
  fetch('/api/v1/auth/logout', {
    method: 'POST',
    headers: authHeaders()
  }).then(function () { goToLogin(); })
    .catch(function () { goToLogin(); });
});

// Page load: token nahi to seedha login. Token hai to /me se
// server se poochho main kaun hoon — localStorage ke naam par
// bharosa nahi, server ke jawab par hai.
if (!getToken()) {
  goToLogin();
} else {
  fetch('/api/v1/auth/me', { headers: authHeaders() })
    .then(function (res) {
      if (!res.ok) { goToLogin(); return null; }
      return res.json();
    })
    .then(function (data) {
      if (!data) { return; }
      currentUsername = data.username;
      document.getElementById('logged-in-as').textContent =
        'Logged in as ' + currentUsername;
      loadFeed(true);
    })
    .catch(function () { goToLogin(); });
}

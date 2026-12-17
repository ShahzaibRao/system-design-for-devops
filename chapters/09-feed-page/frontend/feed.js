// Chapter 9: feed page ka JavaScript.
// Wahi qaaida jo Chapter 8 mein seekha: string concatenation
// sirf, backtick nahi, function handlers, .then() chains.
// Aur sab se zaroori: user ka likha hua hamesha textContent
// se dikhao, inner-HTML se kabhi nahi. Post ka content user
// ka hai — usay HTML samajh kar chalana XSS ka darwaza hai
// (Chapter 11 mein is par hamla aur patch aaye ga).

function getActingUsername() {
  // Session abhi nahi hai (Chapter 10), is liye acting
  // username wahi hai jo form mein type kiya gaya. Is ka
  // matlab hai koi bhi kisi ke naam se like kar sakta hai —
  // ye kamzori jaan boojh kar dikhai ja rahi hai, chhupai nahi.
  return document.getElementById('post-username').value.trim();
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
    var username = getActingUsername();
    if (!username) {
      alert('Please type a username in the create post form first');
      return;
    }
    fetch('/api/v1/posts/' + post.id + '/like', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username })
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
    var username = getActingUsername();
    var text = commentInput.value.trim();
    if (!username || !text) {
      alert('Please type a username and a comment first');
      return;
    }
    fetch('/api/v1/posts/' + post.id + '/comment', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username, text: text })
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
    username: document.getElementById('post-username').value.trim(),
    content: document.getElementById('post-content').value.trim()
  };
  fetch('/api/v1/posts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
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

loadFeed(true);

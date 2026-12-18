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
// Chapter 19: feed ke do mode hain, All aur Following.
// followingSet batata hai Follow button par Follow likhna
// hai ya Unfollow. Ye sirf button ke text ke liye hai,
// asal sach server par hai.
var feedMode = 'all';
var followingSet = {};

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

function updatePostMeta(post) {
  // Chapter 19: targeted update. Like/comment ke baad poori
  // feed dobara load karne se do maslay thay: Load More ke
  // baad page 1 par wapas aa jate thay, aur har action par
  // poori page ke views barh jate thay. Ab sirf usi post ki
  // meta line badalti hai, page wahin rehta hai.
  var el = document.getElementById('post-' + post.id);
  if (!el) { return; }
  var meta = el.querySelector('.post-meta');
  if (!meta) { return; }
  var uniqueText = '';
  if (post.unique_views !== null && post.unique_views !== undefined) {
    uniqueText = ' | ' + post.unique_views + ' unique views';
  } else {
    // Like ke jawab mein unique_views nahi hota. Guard na ho
    // to Like dabate hi unique views meta se gayab ho jayen
    // ge. Purani meta se wo hisa bacha lo.
    var m = meta.textContent.match(/ \| [0-9]+ unique views/);
    if (m) { uniqueText = m[0]; }
  }
  meta.textContent = post.likes_count + ' likes | ' + post.views +
    ' views' + uniqueText + ' | ' + post.comments.length + ' comments';
}

function renderPost(post, postsDiv, incrementViews) {
  var postDiv = document.createElement('div');
  postDiv.className = 'post';
  postDiv.id = 'post-' + post.id;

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
    }).then(function (res) { return res.ok ? res.json() : null; })
      .then(function (updated) { if (updated) { updatePostMeta(updated); } });
  });
  actionsDiv.appendChild(likeButton);
  // Chapter 19: Follow button sirf doosray ki post par.
  // Apni post par Follow ka koi matlab nahi, server bhi
  // self-follow par 400 deta hai.
  if (post.username !== currentUsername) {
    var followButton = document.createElement('button');
    followButton.textContent = followingSet[post.username] ? 'Unfollow' : 'Follow';
    followButton.addEventListener('click', function () {
      var wasFollowing = followingSet[post.username];
      var action = wasFollowing ? 'unfollow' : 'follow';
      fetch('/api/v1/users/' + encodeURIComponent(post.username) + '/' + action, {
        method: 'POST', headers: csrfHeaders(), body: '{}'
      }).then(function () {
        followingSet[post.username] = !wasFollowing;
        followButton.textContent = followingSet[post.username] ? 'Unfollow' : 'Follow';
        // Following mode mein unfollow karte hi us author ki
        // posts wahin se gayab. Server ka set update ho chuka
        // hai, agla Load More unhein wapas nahi laye ga.
        if (feedMode === 'following' && !followingSet[post.username]) {
          var allPosts = postsDiv.querySelectorAll('.post');
          allPosts.forEach(function (el) {
            var a = el.querySelector('.post-author');
            if (a && a.textContent === post.username) { el.remove(); }
          });
        }
      });
    });
    actionsDiv.appendChild(followButton);
  }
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
      }).then(function () {
        var el = document.getElementById('post-' + post.id);
        if (el) { el.remove(); }
      });
    });
    actionsDiv.appendChild(deleteButton);
  }
  postDiv.appendChild(actionsDiv);

  var commentsDiv = document.createElement('div');
  commentsDiv.className = 'post-comments';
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
    }).then(function (res) { return res.ok ? res.json() : null; })
      .then(function (updated) {
        if (!updated) { return; }
        updatePostMeta(updated);
        var box = document.getElementById('post-' + post.id)
          .querySelector('.post-comments');
        var commentP = document.createElement('p');
        commentP.textContent = currentUsername + ': ' + text;
        box.appendChild(commentP);
        commentInput.value = '';
      });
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

// Chapter 17: cursor pagination. nextCursor server ka diya
// hua marker hai: aakhri dekhi hui post ka nishan. Load More
// wahi marker wapas bhejta hai aur agli 20 posts aati hain.
// Page number kahin nahi hai, is liye nayi post upar aa jaye
// to neeche walay pages hilte nahi, duplicate nahi aata.
var nextCursor = null;

function updateLoadMoreButton() {
  var button = document.getElementById('load-more-button');
  if (button) {
    // Button next_cursor se chalta hai, andazay se nahi:
    // cursor hai to button hai, null hai to button gayab.
    // hidden attribute hai, style nahi, taake Chapter 15 ki
    // CSP style-src is mein na phanse.
    button.hidden = !nextCursor;
  }
}

function loadFeed(incrementViews) {
  // loadFeed hamesha page 1 se shuru karta hai: list saaf,
  // cursor reset. Like/comment/nayi post ke baad list aadhi
  // purani aadhi nayi kabhi nahi hoti.
  var url = feedMode === 'following' ? '/api/v1/feed/following' : '/api/v1/feed';
  fetch(url)
    .then(function (res) { return res.json(); })
    .then(function (data) {
      var postsDiv = document.getElementById('posts');
      postsDiv.textContent = '';
      // Flag off ho to server purani list bhejta hai. Dono
      // shaklein samajhna jaan boojh kar hai, taake purana
      // behaviour bhi page par chale.
      var posts = Array.isArray(data) ? data : data.posts;
      nextCursor = Array.isArray(data) ? null : data.next_cursor;
      if (posts.length === 0) {
        postsDiv.textContent = 'No posts yet';
      } else {
        posts.forEach(function (post) {
          renderPost(post, postsDiv, incrementViews);
        });
      }
      updateLoadMoreButton();
    });
}

function loadMore() {
  if (!nextCursor) {
    return;
  }
  // loadMore jorta hai, saaf nahi karta. Nayi dikhne wali
  // posts ke views barhte hain, bilkul pehli load ki tarah:
  // jo post dikhi, wo view hai.
  var base = feedMode === 'following' ? '/api/v1/feed/following' : '/api/v1/feed';
  fetch(base + '?cursor=' + encodeURIComponent(nextCursor))
    .then(function (res) { return res.json(); })
    .then(function (data) {
      var postsDiv = document.getElementById('posts');
      var posts = Array.isArray(data) ? data : data.posts;
      nextCursor = Array.isArray(data) ? null : data.next_cursor;
      posts.forEach(function (post) {
        renderPost(post, postsDiv, true);
      });
      updateLoadMoreButton();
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
    loadFollowingSet();
  }).catch(function () { goToLogin(); });
}

initFeed();

document.getElementById('load-more-button').addEventListener('click', loadMore);

function loadFollowingSet() {
  // Pehle following list, phir feed, taake Follow buttonon ke
  // text pehle render se hi durust hon.
  return fetch('/api/v1/following')
    .then(function (res) { return res.ok ? res.json() : { following: [] }; })
    .then(function (data) {
      followingSet = {};
      (data.following || []).forEach(function (u) { followingSet[u] = true; });
      loadFeed(true);
    })
    .catch(function () { followingSet = {}; loadFeed(true); });
}

// Mode badalna full reload hai, jaan boojh kar: nayi list
// pehli dafa dikh rahi hai, views barhna yahan durust hai.
document.getElementById('all-feed-button').addEventListener('click', function () {
  feedMode = 'all';
  loadFeed(true);
});
document.getElementById('following-feed-button').addEventListener('click', function () {
  feedMode = 'following';
  loadFeed(true);
});

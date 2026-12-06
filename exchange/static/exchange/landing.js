(function () {
  try {
    document.querySelector('.gift-scene').classList.add('animated');
    var prefersReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var ribbonEdge = document.getElementById('ribbonEdge');
    var ribbonFace = document.getElementById('ribbonFace');
    var boxes = Array.prototype.slice.call(document.querySelectorAll('.gift-box'));
    var portraitWrap = document.getElementById('portraitWrap');
    var invitation = document.getElementById('invitation');
    var bridgeSentence = document.getElementById('bridgeSentence');

    if (prefersReduced) {
      boxes.forEach(function (box) { box.classList.add('is-visible'); });
      if (bridgeSentence) bridgeSentence.classList.add('is-visible');
      if (invitation) invitation.classList.add('is-visible');
      return;
    }

    // 1. Ribbon draw animation + sequential box reveal
    if (ribbonEdge && ribbonFace && typeof ribbonFace.getTotalLength === 'function') {
      var len = ribbonFace.getTotalLength();
      [ribbonEdge, ribbonFace].forEach(function (path) {
        path.style.strokeDasharray = len;
        path.style.strokeDashoffset = len;
      });

      setTimeout(function () {
        var duration = 1100;
        var start = null;

        function easeInOut(t) {
          return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        }

        function step(ts) {
          if (!start) start = ts;
          var elapsed = ts - start;
          var progress = Math.min(elapsed / duration, 1);
          var eased = easeInOut(progress);
          var offset = len * (1 - eased);

          ribbonEdge.style.strokeDashoffset = offset;
          ribbonFace.style.strokeDashoffset = offset;

          boxes.forEach(function (box, idx) {
            if (progress >= (idx + 0.5) / boxes.length) {
              box.classList.add('is-visible');
            }
          });

          if (progress < 1) {
            requestAnimationFrame(step);
          } else {
            boxes.forEach(function (box) { box.classList.add('is-visible'); });
          }
        }

        requestAnimationFrame(step);
      }, 300);
    } else {
      boxes.forEach(function (box) { box.classList.add('is-visible'); });
    }

    // 2. Invitation reveal on scroll / visibility
    if ('IntersectionObserver' in window && invitation && bridgeSentence) {
      var invObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            bridgeSentence.classList.add('is-visible');
            invitation.classList.add('is-visible');
            invObserver.disconnect();
          }
        });
      }, { threshold: 0.15 });
      invObserver.observe(invitation);
    } else {
      if (bridgeSentence) bridgeSentence.classList.add('is-visible');
      if (invitation) invitation.classList.add('is-visible');
    }

    // 3. Scroll-linked parallax for portrait & gift boxes
    var ticking = false;
    function updateScroll() {
      ticking = false;
      var scrollY = window.scrollY || window.pageYOffset || 0;
      var maxScroll = 800;
      var ratio = Math.min(Math.max(scrollY / maxScroll, 0), 1);

      if (portraitWrap) {
        var portraitShift = scrollY * 0.1;
        portraitWrap.style.transform = 'translateX(-50%) translateY(' + portraitShift.toFixed(1) + 'px)';
      }

      var boxShift = ratio * 24;
      boxes.forEach(function (box, idx) {
        var angle = (idx / boxes.length) * Math.PI * 2;
        var dx = -Math.cos(angle) * boxShift * 0.6;
        var dy = -Math.sin(angle) * boxShift * 0.6;
        if (box.classList.contains('is-visible')) {
          box.style.transform = 'translate(' + dx.toFixed(1) + 'px, ' + dy.toFixed(1) + 'px) scale(1)';
        }
      });
    }

    window.addEventListener('scroll', function () {
      if (!ticking) {
        requestAnimationFrame(updateScroll);
        ticking = true;
      }
    }, { passive: true });
  } catch (e) {
    // Fallback: ensure all elements are visible
    document.querySelectorAll('.gift-box, .bridge-sentence, .landing-invite').forEach(function (el) {
      el.classList.add('is-visible');
    });
  }
})();

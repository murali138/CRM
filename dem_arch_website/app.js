/**
 * DEM ARCH — Architecture & Spatial Design Studio
 * Interactive Frontend Engine
 */

document.addEventListener('DOMContentLoaded', () => {
  initNavbar();
  initMobileDrawer();
  initProjects();
  initBlueprintSlider();
  initCostEstimator();
  initContactForm();
  initNewsletter();
});

/* ==========================================================================
   1. Navigation & Header
   ========================================================================== */
function initNavbar() {
  const navbar = document.querySelector('.navbar');
  const navLinks = document.querySelectorAll('.nav-link');

  window.addEventListener('scroll', () => {
    if (window.scrollY > 40) {
      navbar.classList.add('scrolled');
    } else {
      navbar.classList.remove('scrolled');
    }

    // ScrollSpy active link
    const scrollPos = window.scrollY + 200;
    document.querySelectorAll('section[id]').forEach(section => {
      const top = section.offsetTop;
      const height = section.offsetHeight;
      const id = section.getAttribute('id');
      if (scrollPos >= top && scrollPos < top + height) {
        navLinks.forEach(link => {
          link.classList.remove('active');
          if (link.getAttribute('href') === `#${id}`) {
            link.classList.add('active');
          }
        });
      }
    });
  });
}

function initMobileDrawer() {
  const menuToggle = document.getElementById('menuToggle');
  const drawer = document.getElementById('mobileDrawer');
  const drawerClose = document.getElementById('drawerClose');
  const drawerLinks = document.querySelectorAll('.drawer-link');

  if (!menuToggle || !drawer) return;

  function openDrawer() {
    drawer.classList.add('open');
    document.body.style.overflow = 'hidden';
  }

  function closeDrawer() {
    drawer.classList.remove('open');
    document.body.style.overflow = '';
  }

  menuToggle.addEventListener('click', openDrawer);
  drawerClose?.addEventListener('click', closeDrawer);

  drawerLinks.forEach(link => {
    link.addEventListener('click', closeDrawer);
  });
}

/* ==========================================================================
   2. Projects & Interactive Modal
   ========================================================================== */
const PROJECTS_DATA = [
  {
    id: 'obsidian-pavilion',
    title: 'The Obsidian Pavilion',
    category: 'residential',
    categoryLabel: 'Residential Architecture',
    year: '2024',
    location: 'Zurich, Switzerland',
    area: '7,400 sq.ft',
    materials: 'Charred Timber, Carbon Concrete, Ultra-Clear Low-E Structural Glass',
    leadArchitect: 'Elena Vance, RIBA',
    image: 'https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'A monolithic cantilever residence seamlessly embedded into the Alpine hillside. Framed by expansive panoramic triple-glazed curtain walls, the home merges interior living with untamed alpine horizons while maintaining a net-zero carbon footprint.',
    highlight: 'Awarded Architectural Digest Best Private Residence 2024.'
  },
  {
    id: 'aura-tower',
    title: 'Aura Tower & Urban Plaza',
    category: 'commercial',
    categoryLabel: 'Commercial & High-Rise',
    year: '2023',
    location: 'Marina South, Singapore',
    area: '620,000 sq.ft',
    materials: 'Anodized Champagne Aluminum, Kinetic Aerodynamic Louvers, Photovoltaic Glass',
    leadArchitect: 'David Morison, AIA',
    image: 'https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'A 48-storey high-rise biophilic workplace designed to combat tropical heat loads through passive ventilation courtyards and cantilevered sky-parks on every fourth floor.',
    highlight: 'LEED Platinum & Singapore BCA Green Mark Super Low Energy certified.'
  },
  {
    id: 'komorebi-sanctuary',
    title: 'Komorebi Sanctuary',
    category: 'residential',
    categoryLabel: 'Residential Architecture',
    year: '2024',
    location: 'Kyoto, Japan',
    area: '4,200 sq.ft',
    materials: 'Aged Hinoki Cypress, Textured Wabi-Sabi Plaster, Basalt Stone',
    leadArchitect: 'Kenji Takahashi',
    image: 'https://images.unsplash.com/photo-1513694203232-719a280e022f?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'Conceived around the interplay of dappled forest light. Traditional Japanese joinery meets cutting-edge seismic structural isolation, featuring an enclosed contemplation garden and rain-reflecting pool.',
    highlight: 'Shortlisted for the World Architecture Festival Villa of the Year.'
  },
  {
    id: 'cantilever-forum',
    title: 'The Cantilever Cultural Forum',
    category: 'cultural',
    categoryLabel: 'Cultural & Public Space',
    year: '2023',
    location: 'Oslo, Norway',
    area: '18,500 sq.m',
    materials: 'Post-Tensioned Architectural Steel, Exposed White Dolomite Concrete',
    leadArchitect: 'Elena Vance & DEM Studio Oslo',
    image: 'https://images.unsplash.com/photo-1511818966892-d7d671e672a2?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'A monumental waterfront civic hub that juts 32 meters over the Oslofjord without ground supports. House to a 900-seat acoustic concert auditorium, contemporary gallery spaces, and a public rooftop plaza.',
    highlight: 'Winner of the European Architectural Excellence Award.'
  },
  {
    id: 'verve-penthouse',
    title: 'Verve Sky Loft & Gallery',
    category: 'interior',
    categoryLabel: 'Interior Architecture',
    year: '2024',
    location: 'Tribeca, New York',
    area: '5,800 sq.ft',
    materials: 'Bookmatched Calacatta Gold Marble, Hand-Patinated Bronze, Smoked French Oak',
    leadArchitect: 'Marcus Sterling',
    image: 'https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'A full-floor duplex transformation prioritizing custom sculptural staircases, invisible climate acoustic baffles, and private art collection sightlines bathed in controlled museum-grade illumination.',
    highlight: 'Featured in Architectural Record & Elle Decor.'
  },
  {
    id: 'solaris-eco-resort',
    title: 'Solaris Eco-Resort & Dunes',
    category: 'sustainable',
    categoryLabel: 'Sustainable & Landscape',
    year: '2025',
    location: 'Algarve, Portugal',
    area: '12,000 sq.m',
    materials: 'Stabilized Rammed Earth, Cork Insulation, Recycled Marine Timber',
    leadArchitect: 'David Morison & Sofia Cabral',
    image: 'https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1400&q=80',
    blueprintImg: 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?auto=format&fit=crop&w=1200&q=80',
    description: 'An off-grid eco-sanctuary integrated into coastal cliff topography. Utilizing subterranean thermal massing, circular greywater wetlands, and 100% solar microgrid power generation.',
    highlight: 'Global Green Architecture Innovation Trophy.'
  }
];

function initProjects() {
  const grid = document.getElementById('projectsGrid');
  const filterBtns = document.querySelectorAll('.filter-btn');

  function renderProjects(filter = 'all') {
    if (!grid) return;
    grid.innerHTML = '';

    const filtered = filter === 'all' 
      ? PROJECTS_DATA 
      : PROJECTS_DATA.filter(p => p.category === filter);

    filtered.forEach(project => {
      const card = document.createElement('div');
      card.className = 'project-card';
      card.setAttribute('data-id', project.id);
      card.innerHTML = `
        <div class="project-thumbnail-wrapper">
          <img class="project-thumbnail" src="${project.image}" alt="${project.title}" loading="lazy" />
          <span class="project-category-badge">${project.categoryLabel}</span>
          <div class="project-overlay"></div>
        </div>
        <div class="project-info">
          <div class="project-meta">
            <span>${project.location}</span>
            <span>${project.year}</span>
          </div>
          <h3 class="project-title">${project.title}</h3>
          <p class="project-desc">${project.description.slice(0, 110)}...</p>
          <div class="project-action-link">
            Explore Blueprint & Specs <i class="lucide-arrow-right">→</i>
          </div>
        </div>
      `;

      card.addEventListener('click', () => openProjectModal(project));
      grid.appendChild(card);
    });
  }

  // Filter Buttons
  filterBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      filterBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const filter = btn.getAttribute('data-filter');
      renderProjects(filter);
    });
  });

  // Initial render
  renderProjects('all');

  // Modal setup
  initModalListeners();
}

function openProjectModal(project) {
  const backdrop = document.getElementById('projectModal');
  if (!backdrop) return;

  document.getElementById('modalImg').src = project.image;
  document.getElementById('modalImg').alt = project.title;
  document.getElementById('modalCategory').textContent = project.categoryLabel;
  document.getElementById('modalTitle').textContent = project.title;
  document.getElementById('modalLocation').textContent = project.location;
  document.getElementById('modalYear').textContent = project.year;
  document.getElementById('modalArea').textContent = project.area;
  document.getElementById('modalArchitect').textContent = project.leadArchitect;
  document.getElementById('modalMaterials').textContent = project.materials;
  document.getElementById('modalDescription').textContent = project.description;
  document.getElementById('modalHighlight').textContent = project.highlight;

  backdrop.classList.add('open');
  document.body.style.overflow = 'hidden';
}

function initModalListeners() {
  const backdrop = document.getElementById('projectModal');
  const closeBtn = document.getElementById('modalClose');

  if (!backdrop) return;

  function closeModal() {
    backdrop.classList.remove('open');
    document.body.style.overflow = '';
  }

  closeBtn?.addEventListener('click', closeModal);

  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop) closeModal();
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && backdrop.classList.contains('open')) {
      closeModal();
    }
  });
}

/* ==========================================================================
   3. Interactive Blueprint Comparison Slider
   ========================================================================== */
function initBlueprintSlider() {
  const container = document.getElementById('blueprintComparison');
  const realLayer = document.getElementById('realLayer');
  const handle = document.getElementById('sliderHandle');

  if (!container || !realLayer || !handle) return;

  let isDragging = false;

  function updateSlider(xPos) {
    const rect = container.getBoundingClientRect();
    let percentage = ((xPos - rect.left) / rect.width) * 100;
    if (percentage < 5) percentage = 5;
    if (percentage > 95) percentage = 95;

    realLayer.style.width = `${percentage}%`;
    handle.style.left = `${percentage}%`;
  }

  function onPointerMove(e) {
    if (!isDragging) return;
    const clientX = e.clientX || (e.touches && e.touches[0].clientX);
    if (clientX) updateSlider(clientX);
  }

  function startDragging(e) {
    isDragging = true;
    const clientX = e.clientX || (e.touches && e.touches[0].clientX);
    if (clientX) updateSlider(clientX);
  }

  function stopDragging() {
    isDragging = false;
  }

  container.addEventListener('mousedown', startDragging);
  window.addEventListener('mousemove', onPointerMove);
  window.addEventListener('mouseup', stopDragging);

  container.addEventListener('touchstart', startDragging, { passive: true });
  window.addEventListener('touchmove', onPointerMove, { passive: true });
  window.addEventListener('touchend', stopDragging);
}

/* ==========================================================================
   4. Interactive Project Cost Estimator
   ========================================================================== */
function initCostEstimator() {
  const typeBtns = document.querySelectorAll('.estimator-type-btn');
  const areaSlider = document.getElementById('areaSlider');
  const areaDisplay = document.getElementById('areaDisplay');
  const tierBtns = document.querySelectorAll('.estimator-tier-btn');
  const estimateOutput = document.getElementById('estimateOutput');
  const requestProposalBtn = document.getElementById('requestProposalBtn');

  if (!areaSlider || !estimateOutput) return;

  let state = {
    type: 'residential',
    typeRate: 280, // base architectural design fee rate in ₹ per sq.ft
    area: parseInt(areaSlider.value, 10) || 4500,
    tierMultiplier: 1.0 // 0.65 for Concept, 1.0 for Full, 1.45 for Turnkey
  };

  const rates = {
    residential: 280,
    commercial: 220,
    interior: 180,
    masterplan: 90
  };

  function formatIndianCurrency(val) {
    if (val >= 10000000) {
      return `₹${(val / 10000000).toFixed(2)} Cr`;
    } else if (val >= 100000) {
      return `₹${(val / 100000).toFixed(1)} Lakhs`;
    } else {
      return `₹${val.toLocaleString('en-IN')}`;
    }
  }

  function calculateEstimate() {
    const base = state.area * rates[state.type] * state.tierMultiplier;
    const min = Math.round(base * 0.9 / 10000) * 10000;
    const max = Math.round(base * 1.15 / 10000) * 10000;

    const formattedShort = `${formatIndianCurrency(min)} — ${formatIndianCurrency(max)}`;
    const formattedExact = `₹${min.toLocaleString('en-IN')} — ₹${max.toLocaleString('en-IN')}`;

    estimateOutput.innerHTML = `
      ${formattedShort}
      <span style="display: block; font-size: 0.9rem; font-weight: 500; color: var(--text-secondary); margin-top: 0.35rem;">(${formattedExact} INR)</span>
    `;

    if (areaDisplay) {
      areaDisplay.textContent = `${state.area.toLocaleString('en-IN')} sq.ft`;
    }
  }

  // Type buttons
  typeBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      typeBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.type = btn.getAttribute('data-type');
      calculateEstimate();
    });
  });

  // Area slider
  areaSlider.addEventListener('input', (e) => {
    state.area = parseInt(e.target.value, 10);
    calculateEstimate();
  });

  // Tier buttons
  tierBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      tierBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.tierMultiplier = parseFloat(btn.getAttribute('data-multiplier')) || 1.0;
      calculateEstimate();
    });
  });

  // Proposal Button Link to Contact Form
  requestProposalBtn?.addEventListener('click', () => {
    const contactSection = document.getElementById('contact');
    const projectTypeSelect = document.getElementById('contactProjectType');
    const messageField = document.getElementById('contactMessage');

    if (projectTypeSelect) {
      projectTypeSelect.value = state.type;
    }
    if (messageField) {
      messageField.value = `I am inquiring about a ${state.type.toUpperCase()} project of approx. ${state.area.toLocaleString()} sq.ft based on the DEM Arch online scope estimate (${estimateOutput.textContent}). Let us discuss availability.`;
    }

    contactSection?.scrollIntoView({ behavior: 'smooth' });
    showToast('Estimator specifications copied to inquiry form below.');
  });

  calculateEstimate();
}

/* ==========================================================================
   5. Contact Form Handling
   ========================================================================== */
function initContactForm() {
  const form = document.getElementById('consultationForm');
  if (!form) return;

  form.addEventListener('submit', (e) => {
    e.preventDefault();

    const name = document.getElementById('contactName')?.value.trim();
    const email = document.getElementById('contactEmail')?.value.trim();

    if (!name || !email) {
      showToast('Please provide your name and email to proceed.', true);
      return;
    }

    const submitBtn = form.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    submitBtn.disabled = true;
    submitBtn.innerHTML = 'Securing Consultation...';

    setTimeout(() => {
      form.reset();
      submitBtn.disabled = false;
      submitBtn.innerHTML = originalText;
      showToast(`Thank you, ${name}! Your consultation request has been forwarded to DEM Arch Senior Partners.`);
    }, 1200);
  });
}

function initNewsletter() {
  const form = document.getElementById('newsletterForm');
  if (!form) return;

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const input = form.querySelector('input[type="email"]');
    if (input && input.value) {
      showToast('Subscribed! You will receive the DEM Arch annual monograph.');
      input.value = '';
    }
  });
}

/* ==========================================================================
   Toast Notification System
   ========================================================================== */
function showToast(message, isError = false) {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = 'toast';
  if (isError) {
    toast.style.borderColor = '#ef4444';
  }

  toast.innerHTML = `
    <span style="color: ${isError ? '#ef4444' : 'var(--accent-gold)'}; font-size: 1.2rem;">
      ${isError ? '✕' : '✓'}
    </span>
    <span style="font-size: 0.85rem; font-weight: 500;">${message}</span>
  `;

  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    toast.style.transition = 'all 0.4s ease';
    setTimeout(() => toast.remove(), 400);
  }, 4500);
}

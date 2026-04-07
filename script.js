// Este script consolida toda a lógica JavaScript do base.html para melhor organização e cache.

document.addEventListener('DOMContentLoaded', function() {
    const body = document.body;

    // --- Theme Toggler ---
    const themeBtn = document.querySelector('.theme-btn');
    const iconSun = document.querySelector('.icon-sun');
    const iconMoon = document.querySelector('.icon-moon');

    // A tema inicial é definido por um script no <head> para evitar o "flash" (FOUC).
    // Esta parte lida com o estado do botão e o evento de clique.
    if (themeBtn && iconSun && iconMoon) {
        const applyThemeVisuals = (theme) => {
            iconSun.style.display = theme === 'dark-mode' ? 'none' : 'block';
            iconMoon.style.display = theme === 'dark-mode' ? 'block' : 'none';
        };

        const saveAndApplyTheme = (theme) => {
            body.classList.remove('dark-mode', 'light-mode');
            body.classList.add(theme);
            localStorage.setItem('theme', theme);
            applyThemeVisuals(theme);
        };

        // Define o estado inicial do ícone do botão
        applyThemeVisuals(localStorage.getItem('theme') || 'light-mode');

        // Adiciona o listener de clique
        themeBtn.addEventListener('click', () => {
            const newTheme = body.classList.contains('dark-mode') ? 'light-mode' : 'dark-mode';
            saveAndApplyTheme(newTheme);
        });
    }

    // --- Responsive Sidebar ---
    const menuBtn = document.querySelector('.mobile-menu-btn');
    const closeBtn = document.getElementById('sidebarCloseBtn');
    const sidebarOverlay = document.querySelector('.sidebar-overlay');

    if (menuBtn && sidebarOverlay) {
        // Abrir Menu
        menuBtn.addEventListener('click', () => {
            body.classList.add('sidebar-visible');
            sidebarOverlay.style.display = 'block';
        });

        // Fechar ao clicar no overlay
        sidebarOverlay.addEventListener('click', () => {
            body.classList.remove('sidebar-visible');
            sidebarOverlay.style.display = 'none';
        });
    }

    // Fechar ao clicar no botão X
    if (closeBtn) {
        closeBtn.addEventListener('click', () => {
            body.classList.remove('sidebar-visible');
            if (sidebarOverlay) sidebarOverlay.style.display = 'none';
        });
    }

    // Garante que o overlay suma se a tela for redimensionada para desktop
    const checkScreenSize = () => {
        if (window.innerWidth > 992) {
            body.classList.remove('sidebar-visible');
            if (sidebarOverlay) sidebarOverlay.style.display = 'none';
        }
    };
    window.addEventListener('resize', checkScreenSize);

    // Fecha dropdowns ao clicar fora
    window.addEventListener('click', (event) => {
        // Fecha o dropdown do usuário
        if (!event.target.closest('.user-dropdown')) {
            const openDropdown = document.getElementById('userMenu');
            if (openDropdown && openDropdown.classList.contains('show')) {
                openDropdown.classList.remove('show');
            }
        }
    });

    // Abre automaticamente o submenu se um item dentro dele estiver ativo
    document.querySelectorAll(".nav-submenu").forEach(menu => {
        if (menu.querySelector("a.active")) {
            menu.style.display = "block";
            const parentButton = menu.previousElementSibling;
            if (parentButton && parentButton.classList.contains('nav-dropdown-btn')) {
                parentButton.classList.add("open", "active-parent");
            }
        }
    });

    // --- Flash Messages para Notificações Toast ---
    const Toast = Swal.mixin({
        toast: true,
        position: 'top-end',
        showConfirmButton: false,
        timer: 4000,
        timerProgressBar: true,
        didOpen: (toast) => {
            toast.addEventListener('mouseenter', Swal.stopTimer);
            toast.addEventListener('mouseleave', Swal.resumeTimer);
        }
    });

    // Lê as mensagens flash do atributo data- no body
    const flashData = body.dataset.flashMessages;
    if (flashData && flashData !== '[]') {
        try {
            const flashMessages = JSON.parse(flashData);
            flashMessages.forEach(([category, message]) => {
                Toast.fire({
                    icon: category === 'message' ? 'info' : category,
                    title: message
                });
            });
        } catch (e) {
            console.error("Erro ao processar mensagens flash:", e);
        }
    }
});

// --- Funções Globais (necessárias para os atributos 'onclick' no HTML) ---
// Deixamos fora do DOMContentLoaded para que fiquem acessíveis globalmente.

function toggleUserMenu() {
    const menu = document.getElementById('userMenu');
    if (menu) {
        menu.classList.toggle('show');
    }
}

function toggleSidebarMenu(menuId, btn) {
    const menu = document.getElementById(menuId);
    if (menu) {
        if (menu.style.display === "block") {
            menu.style.display = "none";
            btn.classList.remove("open");
        } else {
            menu.style.display = "block";
            btn.classList.add("open");
        }
    }
}

// --- GLOBAL LOADER CONTROLS ---
window.showLoader = function(text = "Processando...") {
    const loader = document.getElementById('globalLoader');
    if(loader) {
        const textEl = loader.querySelector('.loader-text');
        if(textEl) textEl.innerText = text;
        loader.classList.add('active');
    }
};
window.hideLoader = function() {
    const loader = document.getElementById('globalLoader');
    if(loader) loader.classList.remove('active');
};
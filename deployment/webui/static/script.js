
let proxmoxData = {};
let nodeImages = [];
let editingVM = null;
let pendingConfig = null;
let busy = false;

const $ = id => document.getElementById(id);


function updateImages() {
    const installation = $("installation").value;
    const select = $("image");
    const previous = select.value;

    select.replaceChildren();

    const placeholder = new Option("Select an image", "");
    placeholder.disabled = true;
    select.add(placeholder);

    nodeImages
        .filter(image => image.type === installation)
        .forEach(image => {
            select.add(new Option(image.name, image.id));
        });

    select.value = [...select.options].some(o => o.value === previous)
        ? previous
        : "";

    toggleCloud();
}

function toggleDesktop() {

    const vm = editingVM?.original;

    const available = vm
        ? (vm.installation || "cloud") === "cloud"
            && vm.image === "local:import/debian-12-genericcloud-amd64.qcow2"
            && (vm.cloud_init?.enabled ?? true)
        : $("installation").value === "cloud"
            && $("image").value === "local:import/debian-12-genericcloud-amd64.qcow2"
            && $("ci_enabled").checked;

    $("desktop-section").hidden = !available;

    if (vm) {
        const desktop = vm.desktop || "terminal";

        $("system-interface").value =
            desktop === "terminal" ? "terminal" : "graphical";

        $("desktop").value =
            desktop === "terminal" ? "xfce" : desktop;
    } else if (!available) {
        $("system-interface").value = "terminal";
    }

    const graphical =
        available && $("system-interface").value === "graphical";

    $("desktop-options").hidden = !graphical;
    $("desktop-note").hidden = !graphical;

    $("system-interface").disabled = !available || Boolean(vm);
    $("desktop").disabled = !graphical || Boolean(vm);
}


function readDesktop() {

    if (
        $("desktop-section").hidden ||
        $("system-interface").value === "terminal"
    ) {
        return "terminal";
    }

    return $("desktop").value;
}


function toggleCloud() {

    const isISO = $("installation").value === "iso";

    $("cloud-section").hidden = isISO;
    $("iso-note").hidden = !isISO;
    $("cloud-fieldset").disabled = isISO || Boolean(editingVM);


    $("ci_fields").style.display =
        $("ci_enabled").checked ? "" : "none";

    $("ci_static").hidden =
        $("ci_mode").value !== "static";

    toggleDesktop();
}


function readCloud() {

    if ($("installation").value === "iso" || !$("ci_enabled").checked) {
        return { enabled: false };
    }

    const mode = $("ci_mode").value;

    const config = {
        enabled: true,
        username: $("ci_username").value.trim(),
        ssh_key: $("ci_key").value.trim(),
        ssh_password: $("ci_ssh_password").checked,
        mode: mode,
        dns: $("ci_dns").value.trim()
    };

    if (mode === "static") {

        config.address = $("ci_address").value.trim();
        config.gateway = $("ci_gateway").value.trim();
    }

    return config;
}


function showCloud(vm) {

    const c = vm.cloud_init || { enabled: true };

    $("ci_enabled").checked = c.enabled;
    $("ci_username").value = c.username || "student";
    $("ci_key").value = c.ssh_key || "";
    $("ci_ssh_password").checked = vm.cloud_init?.ssh_password === true;
    $("ci_mode").value = c.mode || "dhcp";
    $("ci_address").value = c.address || "";
    $("ci_gateway").value = c.gateway || "";
    $("ci_dns").value = c.dns || "";

    // Never display existing passwords

    $("ci_password").value = "";
    $("ci_password").type = "password";
    $("ci_password").placeholder = "Password not displayed";
    $("ci_show_password").checked = false;

    toggleCloud();

    $("cloud-fieldset").disabled = true;
    $("ci_note").hidden = false;
}


function fillSelect(id, values) {

    const select = $(id);

    select.replaceChildren();

    values.forEach(value => {

        const option = document.createElement("option");

        option.value = value;
        option.textContent = value;

        select.appendChild(option);
    });
}


function setSelect(id, value) {

    const select = $(id);

    value = String(value);

    if (![...select.options].some(o => o.value === value)) {

        select.add(new Option(value, value));
    }

    select.value = value;
}


async function getJSON(url) {

    const response = await fetch(url);

    if (!response.ok) {

        throw new Error(`HTTP ${response.status}`);
    }

    return response.json();
}


async function sendRequest(url, method, data) {

    const response = await fetch(url, {

        method: method,

        headers: {

            "Content-Type": "application/json",

            "X-CSRF-Token": document.querySelector(
                'meta[name="csrf-token"]'
            ).content
        },

        body: JSON.stringify(data)
    });

    const result = await response.json();

    if (!response.ok) {

        throw new Error(
            result.error || "Request failed"
        );
    }

    return result;
}


function showStatus(message, error = false) {

    $("commit-status").textContent = message;

    $("commit-status").style.color = error
        ? "#f87171"
        : "#22c55e";
}


function invalidatePreview() {

    pendingConfig = null;

    $("commit-button").disabled = true;

    $("preview").textContent =
        "Generate a new preview.";
}


function lockActions() {

    busy = true;

    document.querySelectorAll("button")
        .forEach(button => {

            button.disabled = true;
        });

    document.querySelectorAll(
        "#vm-form input, #vm-form select, #vm-form textarea"
    ).forEach(field => {

        field.disabled = true;
    });
}


async function loadProxmox() {

    try {

        proxmoxData = await getJSON("/api/proxmox");

        fillSelect(
            "node",
            proxmoxData.nodes.map(n => n.node)
        );

        $("vm_id").value = proxmoxData.next_id;

        document.querySelectorAll("[data-vmid]")
            .forEach(card => {

                const vm = proxmoxData.vms.find(
                    v => String(v.vmid) === card.dataset.vmid
                );

                const status = card.querySelector(".vm-status");

                status.textContent = vm
                    ? vm.status
                    : "Not found";

                status.style.color =
                    vm?.status === "running"
                        ? "#22c55e"
                        : "#9ca3af";
            });

        await loadNode();

        $("proxmox-status").textContent =
            "Proxmox connected";

        $("proxmox-status").style.color =
            "#22c55e";

        $("preview-button").disabled = false;

        document.querySelectorAll(".edit-button")
            .forEach(button => {

                button.disabled = false;
            });

    } catch (error) {

        $("proxmox-status").textContent =
            "Proxmox error: " + error.message;
    }
}


async function loadNode() {

    const node = $("node").value;

    const data = await getJSON(
        `/api/proxmox/${encodeURIComponent(node)}`
    );

    nodeImages = data.images || [];
    updateImages();

    fillSelect(
        "storage",

        data.storage
            .filter(s =>
                s.active &&
                (s.content || "")
                    .split(",")
                    .includes("images")
            )
            .map(s => s.storage)
    );

    fillSelect(
        "bridge",

        data.networks
            .filter(n =>
                ["bridge", "OVSBridge"].includes(n.type)
            )
            .map(n => n.iface)
    );
}


async function editVM(card) {

    if (busy) return;

    busy = true;

    invalidatePreview();

    $("preview-button").disabled = true;

    const name = card.dataset.name;

    const vm = JSON.parse(card.dataset.config);

    editingVM = {
        name: name,
        original: vm
    };

    $("form-title").textContent =
        `Edit VM: ${name}`;

    $("vm_name").value = name;
    $("vm_id").value = vm.id;

    setSelect("node", vm.node);
    setSelect("cores", vm.cores);
    setSelect("memory", vm.memory);

    $("disk").value = vm.disk;
    $("disk").min = vm.disk;

    $("agent").checked = vm.agent;

    $("installation").value = vm.installation || "cloud";
    showCloud(vm);

    $("vm_name").disabled = true;
    $("vm_id").disabled = true;
    $("node").disabled = true;
    $("storage").disabled = true;
    $("image").disabled = true;
    $("installation").disabled = true;

    $("commit-button").textContent =
        "Save Changes";

    $("cancel-button").hidden = false;

    try {

        await loadNode();

        setSelect("storage", vm.storage);
        setSelect("bridge", vm.bridge);
        setSelect("image", vm.image);

        $("preview-button").disabled = false;

    } catch (error) {

        showStatus(error.message, true);

    } finally {

        busy = false;
    }

    $("form-panel").scrollIntoView({
        behavior: "smooth"
    });
}


function cancelEdit() {

    if (busy) return;

    location.reload();
}


function previewConfig(event) {

    event.preventDefault();

    if (busy) return;

    invalidatePreview();

    const name = $("vm_name").value;

    const id = Number($("vm_id").value);

    if (!editingVM) {

        const cards = [
            ...document.querySelectorAll("[data-vmid]")
        ];

        if (
            proxmoxData.vms.some(
                vm => Number(vm.vmid) === id
            ) ||

            cards.some(
                card => Number(card.dataset.vmid) === id
            )
        ) {

            alert("This VM ID is already in use.");

            return;
        }

        if (
            cards.some(
                card => card.dataset.name === name
            )
        ) {

            alert("This VM name already exists.");

            return;
        }
    }

    const config = {

        id: id,
        node: $("node").value,
        cores: Number($("cores").value),
        memory: Number($("memory").value),
        disk: Number($("disk").value),
        storage: $("storage").value,
        bridge: $("bridge").value,
        installation: $("installation").value,
        desktop: readDesktop(),
        image: $("image").value,
        agent: $("agent").checked
    };

    if (!editingVM) {

        config.cloud_init = readCloud();

        if (
            config.installation === "cloud" &&
            !config.cloud_init.enabled &&
            !confirm(
                "Without Cloud-init this cloud image " +
                "may have no usable login. Continue?"
            )
        ) {

            return;
        }
    }

    if (editingVM) {

        const old = editingVM.original;

        if (config.disk < old.disk) {

            alert("Disk size cannot be reduced.");

            return;
        }

        const changes = {};

        ["cores", "memory", "disk", "bridge", "agent"]
            .forEach(key => {

                if (old[key] !== config[key]) {

                    changes[key] = {

                        from: old[key],
                        to: config[key]
                    };
                }
            });

        if (Object.keys(changes).length === 0) {

            $("preview").textContent =
                "No changes detected.";

            return;
        }

        $("preview").textContent =
            JSON.stringify(changes, null, 2);

    } else {

        // Separate preview from the actual configuration

        const preview = structuredClone(config);

        if (preview.cloud_init?.enabled) {

            preview.cloud_init.password =
                $("ci_password").value
                    ? "[Custom password - hidden]"
                    : "[Default password]";
        }

        $("preview").textContent = JSON.stringify(
            { [name]: preview },
            null,
            2
        );
    }

    pendingConfig = {

        name: name,
        config: config,
        original: editingVM?.original
    };

    $("commit-button").disabled = false;
}


async function commitConfig() {

    if (!pendingConfig || busy) return;

    const action = editingVM
        ? "Update"
        : "Create";

    if (!confirm(

        `${action} VM ${pendingConfig.name}?\n` +

        "This will trigger an OpenTofu run."

    )) return;

    const url = editingVM

        ? `/api/vms/${encodeURIComponent(pendingConfig.name)}`

        : "/api/vms/create";

    const method = editingVM
        ? "PUT"
        : "POST";

    // Password is sent only to the local Flask backend

    const payload = { ...pendingConfig };

    if (
        !editingVM &&
        pendingConfig.config.cloud_init?.enabled
    ) {

        payload.password = $("ci_password").value;
    }

    lockActions();

    $("ci_password").value = "";
    $("ci_password").type = "password";
    $("ci_show_password").checked = false;

    showStatus("Committing to GitHub...");

    try {

        await sendRequest(url, method, payload);

        showStatus(
            "Configuration committed! Check your OpenTofu run."
        );

        setTimeout(() => location.reload(), 2000);

    } catch (error) {

        alert(
            error.message +
            "\nRefresh to check the latest configuration."
        );

        location.reload();

    } finally {

        delete payload.password;
    }
}


async function deleteVM(card) {

    if (busy) return;

    const name = card.dataset.name;

    const original = JSON.parse(
        card.dataset.config
    );

    const confirmation = prompt(

        `WARNING: You are deleting VM ${name}.\n\n` +

        "OpenTofu may permanently destroy this VM and its disks.\n\n" +

        "Type the exact VM name to confirm:"
    );

    if (confirmation !== name) return;

    if (!confirm(

        `Remove ${name} from OpenTofu configuration?`

    )) return;

    lockActions();

    card.querySelector(".vm-status").textContent =
        "Committing deletion...";

    try {

        await sendRequest(

            `/api/vms/${encodeURIComponent(name)}`,

            "DELETE",

            {
                confirmation: confirmation,
                original: original
            }
        );

        alert(

            "Deletion committed to GitHub.\n" +

            "OpenTofu will apply the deletion automatically."
        );

        location.reload();

    } catch (error) {

        alert(error.message);

        location.reload();
    }
}


document.addEventListener("DOMContentLoaded", () => {

    $("image").addEventListener("change", toggleDesktop);

    $("system-interface").addEventListener(
        "change",
        toggleDesktop
    );

    $("installation").addEventListener("change", () => {
        invalidatePreview();
        updateImages();
    });

    $("node").addEventListener("change", async () => {

        invalidatePreview();

        $("preview-button").disabled = true;

        busy = true;

        try {

            await loadNode();

            $("preview-button").disabled = false;

        } catch (error) {

            showStatus(error.message, true);

        } finally {

            busy = false;
        }
    });

    $("vm-form").addEventListener(
        "input",
        invalidatePreview
    );

    $("vm-form").addEventListener(
        "change",
        invalidatePreview
    );

    $("vm-form").addEventListener(
        "submit",
        previewConfig
    );

    $("commit-button").addEventListener(
        "click",
        commitConfig
    );

    $("cancel-button").addEventListener(
        "click",
        cancelEdit
    );

    document.querySelectorAll(".vm-card")
        .forEach(card => {

            card.querySelector(".edit-button")
                .addEventListener(
                    "click",
                    () => editVM(card)
                );

            card.querySelector(".delete-button")
                .addEventListener(
                    "click",
                    () => deleteVM(card)
                );
        });

    // Cloud-init settings

    $("ci_enabled").addEventListener(
        "change",
        toggleCloud
    );

    $("ci_mode").addEventListener(
        "change",
        toggleCloud
    );

    // Show or hide password

    $("ci_show_password").addEventListener("change", () => {

        $("ci_password").type =
            $("ci_show_password").checked
                ? "text"
                : "password";
    });

    toggleCloud();

    loadProxmox();
});


document.addEventListener("DOMContentLoaded", () => {

    const logBox = document.getElementById("opentofu-logs");
    const statusBox = document.getElementById("opentofu-log-status");

    if (!logBox || !statusBox) return;

    async function refreshLogs() {

        try {

            const response = await fetch("/api/logs", {
                cache: "no-store",
                headers: {
                    "X-CSRF-Token": document.querySelector(
                        'meta[name="csrf-token"]'
                    ).content
                }
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Log request failed");
            }

            const atBottom =
                logBox.scrollHeight -
                logBox.scrollTop -
                logBox.clientHeight < 60;

            if (logBox.textContent !== data.logs) {

                logBox.textContent =
                    data.logs || "No logs available.";

                if (atBottom) {
                    logBox.scrollTop = logBox.scrollHeight;
                }
            }

            statusBox.textContent = data.status;

            statusBox.style.color =
                data.status === "Failed" ? "#ef4444" :
                data.status === "Running" ? "#eab308" :
                data.status === "Idle" ? "#22c55e" :
                "#9ca3af";

        } catch (error) {

            statusBox.textContent = error.message;
            statusBox.style.color = "#ef4444";
        }

        setTimeout(refreshLogs, 3000);
    }

    refreshLogs();
});


document.addEventListener("DOMContentLoaded", () => {

    const cards = document.querySelectorAll(".vm-card");

    async function powerRequest(url, method = "GET", data = null) {

        const response = await fetch(url, {
            method,
            cache: "no-store",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: data ? JSON.stringify(data) : undefined
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Request failed");
        }

        return result;
    }


    async function refreshPowerStates() {

        if (busy) return;

        try {

            const states = await powerRequest("/api/power/states");

            cards.forEach(card => {

                const config = JSON.parse(card.dataset.config);

                const vm = states.find(v =>
                    String(v.vmid) === card.dataset.vmid &&
                    v.node === config.node &&
                    v.name === card.dataset.name
                );

                const status = vm?.status || "Not found";
                const available = !busy && vm && !vm.lock;

                card.querySelector(".vm-status").textContent = status;

                card.querySelector(".vm-status").style.color =
                    status === "running" ? "#22c55e" : "#9ca3af";

                card.querySelector('[data-power-action="start"]').disabled =
                    !available || status !== "stopped";

                card.querySelector('[data-power-action="shutdown"]').disabled =
                    !available || status !== "running";

                card.querySelector('[data-power-action="reboot"]').disabled =
                    !available || status !== "running";
            });

        } catch (error) {

            cards.forEach(card => {
                card.querySelectorAll("[data-power-action]")
                    .forEach(button => button.disabled = true);
            });
        }
    }


    cards.forEach(card => {

        card.querySelectorAll("[data-power-action]")
            .forEach(button => {

                button.addEventListener("click", async () => {

                    if (busy) return;

                    const action = button.dataset.powerAction;
                    const name = card.dataset.name;
                    const message = card.querySelector(".power-message");

                    if (!confirm(`${action} VM ${name}?`)) return;

                    busy = true;

                    cards.forEach(c => {
                        c.querySelectorAll("[data-power-action]")
                            .forEach(b => b.disabled = true);
                    });

                    message.textContent = "Task requested...";
                    message.style.color = "#eab308";

                    try {

                        const response = await powerRequest(
                            `/api/vms/${encodeURIComponent(name)}/power`,
                            "POST",
                            { action }
                        );

                        message.textContent = "Proxmox task running...";

                        let finished = false;

                        for (let i = 0; i < 100; i++) {

                            await new Promise(resolve =>
                                setTimeout(resolve, 2000)
                            );

                            const task = await powerRequest(
                                `/api/power/task/${encodeURIComponent(response.task)}`
                            );

                            if (task.status === "stopped") {

                                if (task.exitstatus !== "OK") {
                                    throw new Error(
                                        task.exitstatus || "Task failed"
                                    );
                                }

                                finished = true;
                                break;
                            }
                        }

                        message.textContent = finished
                            ? "Power action completed."
                            : "Task still running. Check Proxmox.";

                        message.style.color =
                            finished ? "#22c55e" : "#eab308";

                    } catch (error) {

                        message.textContent = error.message;
                        message.style.color = "#ef4444";

                    } finally {

                        busy = false;
                        await refreshPowerStates();
                    }
                });
            });
    });


    async function pollPowerStates() {

        await refreshPowerStates();
        setTimeout(pollPowerStates, 5000);
    }

    pollPowerStates();
});

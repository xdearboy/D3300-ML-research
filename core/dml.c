#include "dml.h"

void dml_init(DmlRuntime *runtime, const DmlCameraAPI *api) {
    size_t i;
    if (!runtime) return;
    runtime->api = api;
    runtime->count = 0;
    for (i = 0; i < DML_MAX_MODULES; ++i) runtime->modules[i] = 0;
}

int dml_register(DmlRuntime *runtime, const DmlModule *module) {
    size_t i;
    if (!runtime || !module || !module->name || !module->on_event ||
        module->abi_version != DML_ABI_VERSION || runtime->count >= DML_MAX_MODULES)
        return 0;
    for (i = 0; i < runtime->count; ++i) {
        if (runtime->modules[i] == module) return 0;
    }
    if (module->on_load && !module->on_load(module->state, runtime->api)) return 0;
    runtime->modules[runtime->count++] = module;
    return 1;
}

int dml_unregister(DmlRuntime *runtime, const DmlModule *module) {
    size_t i;
    if (!runtime || !module || runtime->count > DML_MAX_MODULES) return 0;
    for (i = 0; i < runtime->count; ++i) {
        if (runtime->modules[i] == module) {
            size_t j;
            runtime->modules[i] = NULL;
            for (j = i + 1; j < runtime->count; ++j) {
                runtime->modules[j - 1] = runtime->modules[j];
            }
            runtime->modules[--runtime->count] = NULL;
            if (module->on_unload) module->on_unload(module->state, runtime->api);
            return 1;
        }
    }
    return 0;
}

void dml_dispatch(DmlRuntime *runtime, const DmlEvent *event) {
    size_t i;
    if (!runtime || !event || runtime->count > DML_MAX_MODULES) return;
    for (i = 0; i < runtime->count; ++i) {
        const DmlModule *module = runtime->modules[i];
        module->on_event(module->state, event, runtime->api);
    }
}

void dml_describe(const DmlRuntime *runtime) {
    size_t i;
    if (!runtime || runtime->count > DML_MAX_MODULES) return;
    for (i = 0; i < runtime->count; ++i) {
        const DmlModule *module = runtime->modules[i];
        if (module->describe) module->describe(module->state, runtime->api);
    }
}

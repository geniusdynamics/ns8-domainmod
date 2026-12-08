<!--
  Copyright (C) 2022 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("settings.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row v-if="error.getConfiguration">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.get-configuration')"
          :description="error.getConfiguration"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <cv-form @submit.prevent="configureModule">
            <NsTextInput
              :label="$t('settings.domainmod_fqdn')"
              placeholder="domainmod.example.org"
              v-model.trim="host"
              class="mg-bottom"
              :invalid-message="$t(error.host)"
              :disabled="loading.getConfiguration || loading.configureModule"
              ref="host"
            />
            <NsToggle
              value="letsEncrypt"
              :label="core.$t('apps_lets_encrypt.request_https_certificate')"
              v-model="isLetsEncryptEnabled"
              :disabled="stillLoading"
              class="mg-bottom"
            >
              <template #tooltip>
                <div class="mg-bottom-sm">
                  {{ core.$t("apps_lets_encrypt.lets_encrypt_tips") }}
                </div>
                <div class="mg-bottom-sm">
                  <cv-link @click="goToCertificates">
                    {{ core.$t("apps_lets_encrypt.go_to_tls_certificates") }}
                  </cv-link>
                </div>
              </template>
              <template slot="text-left">{{
                $t("settings.disabled")
              }}</template>
              <template slot="text-right">{{
                $t("settings.enabled")
              }}</template>
            </NsToggle>
            <cv-row
              v-if="isLetsEncryptCurrentlyEnabled && !isLetsEncryptEnabled"
            >
              <cv-column>
                <NsInlineNotification
                  kind="warning"
                  :title="
                    core.$t('apps_lets_encrypt.lets_encrypt_disabled_warning')
                  "
                  :description="
                    core.$t(
                      'apps_lets_encrypt.lets_encrypt_disabled_warning_description',
                      {
                        node: this.status.node_ui_name
                          ? this.status.node_ui_name
                          : this.status.node,
                      }
                    )
                  "
                  :showCloseButton="false"
                />
              </cv-column>
            </cv-row>
            <NsToggle
              value="httpToHttps"
              :label="$t('settings.http_to_https')"
              v-model="isHttpToHttpsEnabled"
              :disabled="loading.getConfiguration || loading.configureModule"
              class="mg-bottom"
            >
              <template slot="text-left">{{
                $t("settings.disabled")
              }}</template>
              <template slot="text-right">{{
                $t("settings.enabled")
              }}</template>
            </NsToggle>
            <!-- first-run administrator: DomainMOD's web installer is driven with it -->
            <template v-if="!installed">
              <h4 class="mg-bottom-sm">{{ $t("settings.admin_account") }}</h4>
              <NsInlineNotification
                v-if="host"
                kind="warning"
                :title="$t('settings.finish_setup')"
                :description="$t('settings.finish_setup_description')"
                :showCloseButton="false"
                class="mg-bottom"
              />
              <NsTextInput
                :label="$t('settings.admin_username')"
                v-model.trim="adminUsername"
                class="mg-bottom"
                :invalid-message="$t(error.admin_username)"
                :disabled="loading.getConfiguration || loading.configureModule"
                ref="adminUsername"
              />
              <NsTextInput
                :label="$t('settings.admin_email')"
                v-model.trim="adminEmail"
                class="mg-bottom"
                :invalid-message="$t(error.admin_email)"
                :disabled="loading.getConfiguration || loading.configureModule"
                ref="adminEmail"
              />
              <NsTextInput
                type="password"
                :label="$t('settings.admin_password')"
                :helperText="$t('settings.admin_password_hint')"
                v-model="adminPassword"
                class="mg-bottom"
                :invalid-message="$t(error.admin_password)"
                :disabled="loading.getConfiguration || loading.configureModule"
                ref="adminPassword"
              />
            </template>
            <!-- optional single sign-on through an NS8 identity provider -->
            <h4 class="mg-bottom-sm">{{ $t("settings.sso") }}</h4>
            <NsToggle
              value="ssoEnabled"
              :label="$t('settings.sso_enable')"
              v-model="sso.enabled"
              :disabled="stillLoading"
              class="mg-bottom"
            >
              <template #tooltip>
                <div class="mg-bottom-sm">{{ $t("settings.sso_tooltip") }}</div>
              </template>
              <template slot="text-left">{{
                $t("settings.disabled")
              }}</template>
              <template slot="text-right">{{
                $t("settings.enabled")
              }}</template>
            </NsToggle>
            <template v-if="sso.enabled">
              <NsInlineNotification
                v-if="!ssoProviders.length"
                kind="warning"
                :title="$t('settings.sso_no_providers')"
                :showCloseButton="false"
                class="mg-bottom"
              />
              <NsComboBox
                v-model="sso.provider"
                :title="$t('settings.sso_provider')"
                :label="$t('settings.sso_select_provider')"
                :options="ssoProviderOptions"
                :invalid-message="$t(error.sso_provider)"
                :disabled="stillLoading"
                class="mg-bottom"
                @change="sso.domain = ''"
                ref="sso_provider"
              />
              <NsComboBox
                v-if="sso.provider"
                v-model="sso.domain"
                :title="$t('settings.sso_domain')"
                :label="$t('settings.sso_select_domain')"
                :options="ssoDomainOptions"
                :invalid-message="$t(error.sso_domain)"
                :disabled="stillLoading"
                class="mg-bottom"
                ref="sso_domain"
              />
              <p class="mg-bottom">
                {{ $t("settings.sso_callback") }}:
                <code>{{ ssoCallbackUrl }}</code>
              </p>
            </template>
            <cv-row v-if="error.configureModule">
              <cv-column>
                <NsInlineNotification
                  kind="error"
                  :title="$t('action.configure-module')"
                  :description="error.configureModule"
                  :showCloseButton="false"
                />
              </cv-column>
            </cv-row>
            <cv-row v-if="error.getStatus">
              <cv-column>
                <NsInlineNotification
                  kind="error"
                  :title="$t('action.get-status')"
                  :description="error.getStatus"
                  :showCloseButton="false"
                />
              </cv-column>
            </cv-row>
            <cv-row v-if="validationErrorDetails.length">
              <cv-column>
                <NsInlineNotification
                  kind="error"
                  :title="
                    core.$t('apps_lets_encrypt.cannot_obtain_certificate')
                  "
                  :showCloseButton="false"
                >
                  <template #description>
                    <div class="flex flex-col gap-2">
                      <div
                        v-for="(detail, index) in validationErrorDetails"
                        :key="index"
                      >
                        {{ detail }}
                      </div>
                    </div>
                  </template>
                </NsInlineNotification>
              </cv-column>
            </cv-row>
            <NsButton
              kind="primary"
              :icon="Save20"
              :loading="loading.configureModule"
              :disabled="loading.getConfiguration || loading.configureModule"
              >{{ $t("settings.save") }}</NsButton
            >
          </cv-form>
        </cv-tile>
      </cv-column>
    </cv-row>
  </cv-grid>
</template>

<script>
import to from "await-to-js";
import { mapState } from "vuex";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";

export default {
  name: "Settings",
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
  ],
  pageTitle() {
    return this.$t("settings.title") + " - " + this.appName;
  },
  data() {
    return {
      q: {
        page: "settings",
      },
      status: {},
      validationErrorDetails: [],
      urlCheckInterval: null,
      host: "",
      installed: true,
      adminUsername: "",
      adminEmail: "",
      adminPassword: "",
      sso: {
        enabled: false,
        provider: "",
        domain: "",
      },
      ssoProviders: [],
      isLetsEncryptEnabled: false,
      isLetsEncryptCurrentlyEnabled: false,
      isHttpToHttpsEnabled: true,
      loading: {
        getConfiguration: false,
        configureModule: false,
        getStatus: false,
      },
      error: {
        getConfiguration: "",
        configureModule: "",
        host: "",
        lets_encrypt: "",
        http2https: "",
        admin_username: "",
        admin_email: "",
        admin_password: "",
        sso: "",
        sso_provider: "",
        sso_domain: "",
        getStatus: false,
      },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    ssoProviderOptions() {
      const options = this.ssoProviders.map((provider) => ({
        name: provider.module,
        label: `${provider.label} (${provider.module})`,
        value: provider.id,
      }));
      // A saved provider that is stopped right now stays selectable
      if (
        this.sso.provider &&
        !options.some((option) => option.value === this.sso.provider)
      ) {
        options.push({
          name: this.sso.provider,
          label: this.$t("settings.sso_provider_unavailable"),
          value: this.sso.provider,
        });
      }
      return options;
    },
    selectedSsoProvider() {
      return this.ssoProviders.find(
        (provider) => provider.id === this.sso.provider
      );
    },
    ssoDomainOptions() {
      const domains = this.selectedSsoProvider
        ? [...this.selectedSsoProvider.domains]
        : [];
      if (this.sso.domain && !domains.includes(this.sso.domain)) {
        domains.push(this.sso.domain);
      }
      return domains.map((domain) => ({
        name: domain,
        label: domain,
        value: domain,
      }));
    },
    ssoCallbackUrl() {
      return "https://" + (this.host || "<host>") + "/sso/callback.php";
    },
    stillLoading() {
      return (
        this.loading.getConfiguration ||
        this.loading.configureModule ||
        this.loading.getStatus
      );
    },
  },
  created() {
    this.getConfiguration();
    this.getStatus();
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.urlCheckInterval = vm.initUrlBindingForApp(vm, vm.q.page);
    });
  },
  beforeRouteLeave(to, from, next) {
    clearInterval(this.urlCheckInterval);
    next();
  },
  methods: {
    goToCertificates() {
      this.core.$router.push("/settings/tls-certificates");
    },
    async getStatus() {
      this.loading.getStatus = true;
      this.error.getStatus = "";
      const taskAction = "get-status";
      const eventId = this.getUuid();
      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getStatusAborted
      );
      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getStatusCompleted
      );
      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];
      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.getStatus = this.getErrorMessage(err);
        this.loading.getStatus = false;
        return;
      }
    },
    getStatusAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getStatus = this.$t("error.generic_error");
      this.loading.getStatus = false;
    },
    getStatusCompleted(taskContext, taskResult) {
      this.status = taskResult.output;
      this.loading.getStatus = false;
    },
    async getConfiguration() {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      const taskAction = "get-configuration";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getConfigurationAborted
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getConfigurationCompleted
      );

      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.getConfiguration = this.getErrorMessage(err);
        this.loading.getConfiguration = false;
        return;
      }
    },
    getConfigurationAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getConfiguration = this.$t("error.generic_error");
      this.loading.getConfiguration = false;
    },
    getConfigurationCompleted(taskContext, taskResult) {
      const config = taskResult.output;
      this.host = config.host;
      this.installed = config.installed;
      this.isLetsEncryptEnabled = config.lets_encrypt;
      this.isLetsEncryptCurrentlyEnabled = config.lets_encrypt;
      this.isHttpToHttpsEnabled = config.http2https;
      this.sso.enabled = config.sso ? config.sso.enabled : false;
      this.sso.provider = config.sso ? config.sso.provider : "";
      this.sso.domain = config.sso ? config.sso.domain : "";
      this.ssoProviders = config.sso_providers || [];

      this.loading.getConfiguration = false;
      this.focusElement("host");
    },
    configureModuleData() {
      const data = {
        host: this.host,
        lets_encrypt: this.isLetsEncryptEnabled,
        http2https: this.isHttpToHttpsEnabled,
      };
      // Only the first configuration needs the administrator account: once
      // DomainMOD is installed these are empty and must not be sent
      if (!this.installed) {
        data.admin_username = this.adminUsername;
        data.admin_email = this.adminEmail;
        data.admin_password = this.adminPassword;
      }
      data.sso = {
        enabled: this.sso.enabled,
        provider: this.sso.provider,
        domain: this.sso.domain,
      };
      return data;
    },
    validateConfigureModule() {
      this.clearErrors(this);
      this.validationErrorDetails = [];

      let isValidationOk = true;
      if (!this.host) {
        this.error.host = "common.required";

        if (isValidationOk) {
          this.focusElement("host");
        }
        isValidationOk = false;
      }
      if (!this.installed) {
        if (!this.adminUsername) {
          this.error.admin_username = "common.required";
          if (isValidationOk) {
            this.focusElement("adminUsername");
          }
          isValidationOk = false;
        }
        if (!this.adminEmail) {
          this.error.admin_email = "common.required";
          if (isValidationOk) {
            this.focusElement("adminEmail");
          }
          isValidationOk = false;
        }
        if (!this.adminPassword || this.adminPassword.length < 8) {
          this.error.admin_password = "common.required";
          if (isValidationOk) {
            this.focusElement("adminPassword");
          }
          isValidationOk = false;
        }
      }
      if (this.sso.enabled) {
        if (!this.sso.provider) {
          this.error.sso_provider = "common.required";
          if (isValidationOk) {
            this.focusElement("sso_provider");
          }
          isValidationOk = false;
        }
        if (!this.sso.domain) {
          this.error.sso_domain = "common.required";
          if (isValidationOk) {
            this.focusElement("sso_domain");
          }
          isValidationOk = false;
        }
      }
      return isValidationOk;
    },
    configureModuleValidationFailed(validationErrors) {
      this.loading.configureModule = false;
      let focusAlreadySet = false;
      for (const validationError of validationErrors) {
        const param = validationError.parameter;
        if (validationError.details) {
          // show inline error notification with details
          this.validationErrorDetails = validationError.details
            .split("\n")
            .filter((detail) => detail.trim() !== "");
        } else {
          // set i18n error message
          this.error[param] = this.$t("settings." + validationError.error);
          if (!focusAlreadySet) {
            this.focusElement(param);
            focusAlreadySet = true;
          }
        }
      }
    },
    async configureModule() {
      this.error.test_imap = false;
      this.error.test_smtp = false;
      const isValidationOk = this.validateConfigureModule();
      if (!isValidationOk) {
        return;
      }

      this.loading.configureModule = true;
      const taskAction = "configure-module";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.configureModuleAborted
      );

      // register to task validation
      this.core.$root.$once(
        `${taskAction}-validation-failed-${eventId}`,
        this.configureModuleValidationFailed
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.configureModuleCompleted
      );
      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          data: this.configureModuleData(),
          extra: {
            title: this.$t("settings.instance_configuration", {
              instance: this.instanceName,
            }),
            description: this.$t("settings.configuring"),
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.configureModule = this.getErrorMessage(err);
        this.loading.configureModule = false;
        return;
      }
    },
    configureModuleAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.configureModule = this.$t("error.generic_error");
      this.loading.configureModule = false;
    },
    configureModuleCompleted() {
      this.loading.configureModule = false;

      // reload configuration; the administrator password is never kept
      this.adminPassword = "";
      this.getConfiguration();
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";
.mg-bottom {
  margin-bottom: $spacing-06;
}

.maxwidth {
  max-width: 38rem;
}
</style>

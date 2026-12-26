window.tcDeskApi = {
  invoke(method, payload = {}) {
    return new Promise((resolve, reject) => {
      window.tcDesk.dispatch(method, JSON.stringify(payload), (raw) => {
        let result;
        try {
          result = JSON.parse(raw);
        } catch {
          reject(new Error("The local application returned an invalid response."));
          return;
        }
        if (!result.ok) {
          reject(new Error(result.error || "The action could not be completed."));
          return;
        }
        resolve(result.data);
      });
    });
  },
};

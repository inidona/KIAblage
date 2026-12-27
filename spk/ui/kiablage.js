/* Meldet die KI-Ablage als DSM-Anwendung an. Die Seite selbst laeuft in einem iframe im DSM-Fenster. */
Ext.ns("KIAblage");

Ext.define("KIAblage.AppInstance", {
    extend: "SYNO.SDS.AppInstance",
    appWindowName: "KIAblage.AppWindow",
    constructor: function () {
        this.callParent(arguments);
    }
});

Ext.define("KIAblage.AppWindow", {
    extend: "SYNO.SDS.AppWindow",
    constructor: function (config) {
        this.callParent([Ext.apply({
            width: 1180,
            height: 740,
            minWidth: 420,
            minHeight: 360,
            resizable: true,
            maximizable: true,
            minimizable: true,
            layout: "fit",
            border: false,
            items: [{
                xtype: "box",
                autoEl: {
                    tag: "iframe",
                    src: "/webman/3rdparty/KIAblage/index.cgi",
                    title: "KI-Ablage",
                    frameborder: "0",
                    style: "width:100%;height:100%;border:0"
                }
            }]
        }, config)]);
    }
});

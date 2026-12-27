/* Nur in der Testversion: zweiter Eintrag, an dem sich die DSM-Berechtigungen gefahrlos ausprobieren lassen. */
Ext.ns("KIAblage");

Ext.define("KIAblage.PrivTest", {
    extend: "SYNO.SDS.AppInstance",
    appWindowName: "KIAblage.AppWindow",
    constructor: function () {
        this.callParent(arguments);
    }
});
